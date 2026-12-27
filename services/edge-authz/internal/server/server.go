// Package server implements Envoy's ext_authz contract
// (envoy.service.auth.v3.Authorization). Build-gated in the sandbox
// (go-control-plane is not in the module cache). It is deliberately thin: every
// decision rule lives in internal/token and internal/authz, which are unit
// tested offline. This file only translates between Envoy's wire types and that
// pure core, and fails closed on any error.
package server

import (
	"context"
	"log/slog"

	authv3 "github.com/envoyproxy/go-control-plane/envoy/service/auth/v3"
	typev3 "github.com/envoyproxy/go-control-plane/envoy/type/v3"
	"google.golang.org/genproto/googleapis/rpc/status"
	"google.golang.org/grpc/codes"

	"github.com/arthur/edge-authz/internal/authz"
	"github.com/arthur/edge-authz/internal/token"
)

// Server is the ext_authz gRPC handler.
type Server struct {
	authv3.UnimplementedAuthorizationServer
	verifier   *token.Verifier
	authorizer *authz.Authorizer
	log        *slog.Logger
}

func New(v *token.Verifier, a *authz.Authorizer, log *slog.Logger) *Server {
	return &Server{verifier: v, authorizer: a, log: log}
}

// Check validates the access JWT, then asks the Authorizer. Any failure —
// missing/invalid token, unmapped route, SpiceDB error, or an explicit deny —
// results in a denied response (fail closed). Only a verified token plus an
// allow lets the request through.
func (s *Server) Check(ctx context.Context, req *authv3.CheckRequest) (*authv3.CheckResponse, error) {
	http := req.GetAttributes().GetRequest().GetHttp()
	method, path := http.GetMethod(), http.GetPath()

	bearer := token.ExtractBearer(http.GetHeaders()["authorization"])
	if bearer == "" {
		return denied(codes.Unauthenticated, typev3.StatusCode_Unauthorized, "missing bearer token"), nil
	}
	claims, err := s.verifier.Verify(bearer)
	if err != nil {
		s.log.Info("token rejected", "method", method, "path", path, "err", err)
		return denied(codes.Unauthenticated, typev3.StatusCode_Unauthorized, "invalid token"), nil
	}

	allowed, err := s.authorizer.Authorize(ctx, claims.Sub, method, path)
	if err != nil {
		s.log.Info("authz denied", "sub", claims.Sub, "method", method, "path", path, "err", err)
		return denied(codes.PermissionDenied, typev3.StatusCode_Forbidden, "forbidden"), nil
	}
	if !allowed {
		return denied(codes.PermissionDenied, typev3.StatusCode_Forbidden, "forbidden"), nil
	}
	return allow(), nil
}

func allow() *authv3.CheckResponse {
	return &authv3.CheckResponse{
		Status:       &status.Status{Code: int32(codes.OK)},
		HttpResponse: &authv3.CheckResponse_OkResponse{OkResponse: &authv3.OkHttpResponse{}},
	}
}

func denied(grpcCode codes.Code, httpStatus typev3.StatusCode, body string) *authv3.CheckResponse {
	return &authv3.CheckResponse{
		Status: &status.Status{Code: int32(grpcCode)},
		HttpResponse: &authv3.CheckResponse_DeniedResponse{
			DeniedResponse: &authv3.DeniedHttpResponse{
				Status: &typev3.HttpStatus{Code: httpStatus},
				Body:   body,
			},
		},
	}
}
