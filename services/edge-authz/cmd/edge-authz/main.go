// Command edge-authz runs the Envoy ext_authz translator (ADR-0001).
package main

import (
	"context"
	"io"
	"log/slog"
	"net"
	"net/http"
	"os"
	"os/signal"
	"syscall"
	"time"

	"github.com/arthur/edge-authz/internal/authz"
	"github.com/arthur/edge-authz/internal/config"
	"github.com/arthur/edge-authz/internal/server"
	"github.com/arthur/edge-authz/internal/spicedb"
	"github.com/arthur/edge-authz/internal/telemetry"
	"github.com/arthur/edge-authz/internal/token"
)

func main() {
	log := slog.New(telemetry.LogHandler{Handler: slog.NewJSONHandler(os.Stdout, nil)})

	cfg, err := config.Load()
	if err != nil {
		log.Error("config", "err", err)
		os.Exit(1)
	}

	stopTelemetry, err := telemetry.Setup(context.Background())
	if err != nil {
		log.Error("telemetry", "err", err)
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

	grpcServer := server.NewGRPC(server.New(verifier, authz.NewAuthorizer(checker), log))

	// On SIGTERM finish in-flight checks; Serve then returns nil.
	stop := make(chan os.Signal, 1)
	signal.Notify(stop, syscall.SIGTERM, os.Interrupt)
	go func() {
		<-stop
		grpcServer.GracefulStop()
	}()

	log.Info("edge-authz listening", "addr", cfg.ListenAddr, "spicedb", cfg.SpiceDBAddr)
	if err := grpcServer.Serve(lis); err != nil {
		log.Error("serve", "err", err)
		os.Exit(1)
	}

	ctx, cancel := context.WithTimeout(context.Background(), 5*time.Second)
	defer cancel()
	if err := stopTelemetry(ctx); err != nil {
		log.Error("flush telemetry", "err", err)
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
	defer func() { _ = resp.Body.Close() }()
	body, err := io.ReadAll(resp.Body)
	if err != nil {
		return nil, err
	}
	return token.NewVerifierFromJWKS(body, cfg.ExpectedIss, cfg.ExpectedAud)
}
