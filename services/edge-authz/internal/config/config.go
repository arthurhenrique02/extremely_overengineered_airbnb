// Package config loads edge-authz's runtime configuration from the environment.
package config

import (
	"fmt"
	"os"
)

type Config struct {
	ListenAddr      string // ext_authz gRPC listen address (Envoy dials this)
	JWKSURL         string // auth's JWKS endpoint (fetched once at startup)
	ExpectedIss     string // access-token issuer (auth's internal jwt_issuer)
	ExpectedAud     string // access-token audience (the API audience)
	SpiceDBAddr     string // SpiceDB gRPC endpoint
	SpiceDBToken    string // SpiceDB preshared key
	SpiceDBInsecure bool   // plaintext gRPC to SpiceDB (local only)
}

func getenv(key, def string) string {
	if v := os.Getenv(key); v != "" {
		return v
	}
	return def
}

// Load reads EDGE_AUTHZ_* vars. The SpiceDB token is required (fail closed if
// missing); the rest default to the local-kind topology.
func Load() (Config, error) {
	c := Config{
		ListenAddr:      getenv("EDGE_AUTHZ_LISTEN", ":9191"),
		JWKSURL:         getenv("EDGE_AUTHZ_JWKS_URL", "http://auth-service.microservices:8000/.well-known/jwks.json"),
		ExpectedIss:     getenv("EDGE_AUTHZ_EXPECTED_ISS", "auth-service"),
		ExpectedAud:     getenv("EDGE_AUTHZ_EXPECTED_AUD", "airbnb-clients"),
		SpiceDBAddr:     getenv("EDGE_AUTHZ_SPICEDB_ADDR", "spicedb.microservices:50051"),
		SpiceDBToken:    os.Getenv("EDGE_AUTHZ_SPICEDB_TOKEN"),
		SpiceDBInsecure: getenv("EDGE_AUTHZ_SPICEDB_INSECURE", "true") == "true",
	}
	if c.SpiceDBToken == "" {
		return Config{}, fmt.Errorf("EDGE_AUTHZ_SPICEDB_TOKEN is required")
	}
	return c, nil
}
