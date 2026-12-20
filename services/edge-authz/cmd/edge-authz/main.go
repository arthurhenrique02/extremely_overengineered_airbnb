// Command edge-authz runs the Envoy ext_authz translator (ADR-0001).
// Build-gated in the sandbox (grpc / go-control-plane / authzed-go are not in
// the module cache); built and run in CI and in-cluster.
package main

import (
	"context"
	"io"
	"log/slog"
	"net"
	"net/http"
	"os"
	"time"

	authv3 "github.com/envoyproxy/go-control-plane/envoy/service/auth/v3"
	"google.golang.org/grpc"
	"google.golang.org/grpc/health"
	healthpb "google.golang.org/grpc/health/grpc_health_v1"

	"github.com/arthur/edge-authz/internal/authz"
	"github.com/arthur/edge-authz/internal/config"
	"github.com/arthur/edge-authz/internal/server"
	"github.com/arthur/edge-authz/internal/spicedb"
	"github.com/arthur/edge-authz/internal/token"
)

func main() {
	log := slog.New(slog.NewJSONHandler(os.Stdout, nil))

	cfg, err := config.Load()
	if err != nil {
		log.Error("config", "err", err)
		os.Exit(1)
	}

	verifier, err := loadVerifier(cfg)
	if err != nil {
		log.Error("load jwks", "err", err)
		os.Exit(1)
	}

	checker, err := spicedb.New(cfg.SpiceDBAddr, cfg.SpiceDBToken, cfg.SpiceDBInsecure)
	if err != nil {
		log.Error("spicedb client", "err", err)
		os.Exit(1)
	}

	lis, err := net.Listen("tcp", cfg.ListenAddr)
	if err != nil {
		log.Error("listen", "err", err)
		os.Exit(1)
	}

	grpcServer := grpc.NewServer()
	authv3.RegisterAuthorizationServer(grpcServer, server.New(verifier, authz.NewAuthorizer(checker), log))
	// gRPC health so k8s probes (and Envoy) can see readiness.
	healthpb.RegisterHealthServer(grpcServer, health.NewServer())

	log.Info("edge-authz listening", "addr", cfg.ListenAddr, "spicedb", cfg.SpiceDBAddr)
	if err := grpcServer.Serve(lis); err != nil {
		log.Error("serve", "err", err)
		os.Exit(1)
	}
}

// loadVerifier fetches auth's JWKS once at startup. Keys rotate rarely (kid
// rollover is a separate flow); a periodic refresh is a Fase 2 concern.
func loadVerifier(cfg config.Config) (*token.Verifier, error) {
	ctx, cancel := context.WithTimeout(context.Background(), 10*time.Second)
	defer cancel()

	req, err := http.NewRequestWithContext(ctx, http.MethodGet, cfg.JWKSURL, nil)
	if err != nil {
		return nil, err
	}
	resp, err := http.DefaultClient.Do(req)
	if err != nil {
		return nil, err
	}
	defer resp.Body.Close()
	body, err := io.ReadAll(resp.Body)
	if err != nil {
		return nil, err
	}
	return token.NewVerifierFromJWKS(body, cfg.ExpectedIss, cfg.ExpectedAud)
}
