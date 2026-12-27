package server_test

import (
	"context"
	"crypto/ed25519"
	"crypto/rand"
	"encoding/base64"
	"encoding/json"
	"io"
	"log/slog"
	"net"
	"strings"
	"testing"
	"time"

	v1 "github.com/authzed/authzed-go/proto/authzed/api/v1"
	authv3 "github.com/envoyproxy/go-control-plane/envoy/service/auth/v3"
	"go.opentelemetry.io/otel"
	"go.opentelemetry.io/otel/propagation"
	sdktrace "go.opentelemetry.io/otel/sdk/trace"
	"go.opentelemetry.io/otel/sdk/trace/tracetest"
	"go.opentelemetry.io/otel/trace"
	"google.golang.org/grpc"
	"google.golang.org/grpc/codes"
	"google.golang.org/grpc/credentials/insecure"
	"google.golang.org/grpc/metadata"

	"github.com/arthur/edge-authz/internal/authz"
	"github.com/arthur/edge-authz/internal/server"
	"github.com/arthur/edge-authz/internal/spicedb"
	"github.com/arthur/edge-authz/internal/token"
)

const (
	traceID     = "0af7651916cd43dd8448eb211c80319c"
	envoySpanID = "b7ad6b7169203331"
)

// fakeSpiceDB is a real gRPC server that allows everything and records the
// trace header it was sent, so propagation is observed from the outside.
type fakeSpiceDB struct {
	v1.UnimplementedPermissionsServiceServer
	traceparent string
}

func (f *fakeSpiceDB) CheckPermission(ctx context.Context, _ *v1.CheckPermissionRequest) (*v1.CheckPermissionResponse, error) {
	md, _ := metadata.FromIncomingContext(ctx)
	f.traceparent = strings.Join(md.Get("traceparent"), ",")
	return &v1.CheckPermissionResponse{
		Permissionship: v1.CheckPermissionResponse_PERMISSIONSHIP_HAS_PERMISSION,
	}, nil
}

func serve(t *testing.T, s *grpc.Server) string {
	t.Helper()
	lis, err := net.Listen("tcp", "127.0.0.1:0")
	if err != nil {
		t.Fatalf("listen: %v", err)
	}
	go func() { _ = s.Serve(lis) }()
	t.Cleanup(s.Stop)
	return lis.Addr().String()
}

// signedToken returns a verifier and a token it accepts.
func signedToken(t *testing.T) (*token.Verifier, string) {
	t.Helper()
	b64 := base64.RawURLEncoding.EncodeToString
	pub, priv, err := ed25519.GenerateKey(rand.Reader)
	if err != nil {
		t.Fatalf("keygen: %v", err)
	}
	jwks, _ := json.Marshal(map[string]any{"keys": []map[string]any{{
		"kty": "OKP", "crv": "Ed25519", "alg": "EdDSA", "use": "sig", "kid": "k", "x": b64(pub),
	}}})
	v, err := token.NewVerifierFromJWKS(jwks, "iss", "aud")
	if err != nil {
		t.Fatalf("verifier: %v", err)
	}
	header, _ := json.Marshal(map[string]any{"alg": "EdDSA", "typ": "JWT", "kid": "k"})
	claims, _ := json.Marshal(map[string]any{
		"sub": "u1", "iss": "iss", "aud": "aud", "exp": time.Now().Add(time.Hour).Unix(),
	})
	input := b64(header) + "." + b64(claims)
	return v, input + "." + b64(ed25519.Sign(priv, []byte(input)))
}

// Envoy's ext_authz call carries the request's trace. edge-authz must continue
// it and hand it on to SpiceDB, or the waterfall breaks at the edge.
func TestCheck_ContinuesEnvoyTraceIntoSpiceDB(t *testing.T) {
	spans := tracetest.NewSpanRecorder()
	otel.SetTracerProvider(sdktrace.NewTracerProvider(sdktrace.WithSpanProcessor(spans)))
	otel.SetTextMapPropagator(propagation.TraceContext{})

	fake := &fakeSpiceDB{}
	spiceServer := grpc.NewServer()
	v1.RegisterPermissionsServiceServer(spiceServer, fake)
	checker, err := spicedb.New(serve(t, spiceServer), "key", true)
	if err != nil {
		t.Fatalf("checker: %v", err)
	}

	verifier, bearer := signedToken(t)
	log := slog.New(slog.NewJSONHandler(io.Discard, nil))
	addr := serve(t, server.NewGRPC(server.New(verifier, authz.NewAuthorizer(checker), log)))

	conn, err := grpc.NewClient(addr, grpc.WithTransportCredentials(insecure.NewCredentials()))
	if err != nil {
		t.Fatalf("dial: %v", err)
	}
	t.Cleanup(func() { _ = conn.Close() })

	ctx := metadata.AppendToOutgoingContext(context.Background(),
		"traceparent", "00-"+traceID+"-"+envoySpanID+"-01")
	resp, err := authv3.NewAuthorizationClient(conn).Check(ctx, &authv3.CheckRequest{
		Attributes: &authv3.AttributeContext{Request: &authv3.AttributeContext_Request{
			Http: &authv3.AttributeContext_HttpRequest{
				Method:  "GET",
				Path:    "/v1/users/me",
				Headers: map[string]string{"authorization": "Bearer " + bearer},
			},
		}},
	})
	if err != nil {
		t.Fatalf("check: %v", err)
	}
	if got := codes.Code(resp.GetStatus().GetCode()); got != codes.OK {
		t.Fatalf("status = %v, want OK", got)
	}

	var in, out sdktrace.ReadOnlySpan
	deadline := time.Now().Add(2 * time.Second) // the server span ends just after the reply
	for (in == nil || out == nil) && time.Now().Before(deadline) {
		for _, s := range spans.Ended() {
			switch s.SpanKind() {
			case trace.SpanKindServer:
				in = s
			case trace.SpanKindClient:
				out = s
			}
		}
		time.Sleep(5 * time.Millisecond)
	}
	if in == nil || out == nil {
		t.Fatalf("want a server and a client span, got %d spans", len(spans.Ended()))
	}
	if got := in.SpanContext().TraceID().String(); got != traceID {
		t.Errorf("server span trace = %s, want Envoy's %s", got, traceID)
	}
	if got := in.Parent().SpanID().String(); got != envoySpanID {
		t.Errorf("server span parent = %s, want Envoy's span %s", got, envoySpanID)
	}
	if out.Parent().SpanID() != in.SpanContext().SpanID() {
		t.Error("the SpiceDB call must be a child of the Check span")
	}
	if want := "00-" + traceID + "-" + out.SpanContext().SpanID().String() + "-01"; fake.traceparent != want {
		t.Errorf("SpiceDB received traceparent %q, want %q", fake.traceparent, want)
	}
}
