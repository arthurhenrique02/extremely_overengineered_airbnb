# edge-authz

The standalone Go translator that lets **Envoy** ask **SpiceDB** for an
authorization decision (ADR-0001). Envoy's `ext_authz` filter calls this service
before forwarding a request upstream; it validates the access JWT offline,
derives the resource from the path, asks SpiceDB `CheckPermission`, and returns
allow/deny. It is the project's **PEP**; SpiceDB is the **PDP**.

```
Envoy --ext_authz gRPC--> edge-authz --CheckPermission gRPC--> SpiceDB
                               |
                               +-- verifies the access JWT against auth's JWKS (offline)
```

## Layout

| Package | Role | Verified |
|---|---|---|
| `internal/token` | access-JWT verify (EdDSA/RS256, **stdlib only**) + Bearer extraction | ✅ `go test` (offline) |
| `internal/authz` | path→resource mapping + allow/deny decision (fake checker) | ✅ `go test` (offline) |
| `internal/spicedb` | real `authz.Checker` over SpiceDB gRPC | integration (Docker) |
| `internal/server` | Envoy `ext_authz` `Check` handler (go-control-plane) | component (in-cluster) |
| `internal/config` | `EDGE_AUTHZ_*` env | — |
| `cmd/edge-authz` | wiring: fetch JWKS → serve gRPC | — |

The security-critical core (token verify, decision) is **pure and stdlib-only**,
so it carries no third-party JWT dependency and is fully unit-tested without a
network, Docker, or the gRPC stack. The transport/SpiceDB layers are thin.

## Decision rules

- **Fail closed.** A missing/invalid token, an unmapped route, a SpiceDB error,
  or an explicit deny all return *denied*. Only a verified token **and** an
  allow let the request through.
- **Access token** (not the id_token): `iss=auth-service`, `aud=airbnb-clients`,
  subject from `sub`. Both expectations are configurable.
- **Mapping:** `GET /v1/users/{id}` → `account:{id}#view`;
  `PUT|PATCH|DELETE /v1/users/{id}` → `account:{id}#edit`. More resources
  (Fase 2 `listing`, …) extend `internal/authz/resource.go` in one place.

## Test

```bash
golangci-lint run                  # gofmt, vet, staticcheck, errcheck, ...
go test ./...                      # unit tests, no Docker
go test -tags integration ./...    # plus a real SpiceDB via Testcontainers
```

Telemetry is off unless `OTEL_EXPORTER_OTLP_ENDPOINT` is set. See
[`docs/fase-1-observability.md`](../../docs/fase-1-observability.md).

## Config (`EDGE_AUTHZ_*`)

| Var | Default | Meaning |
|---|---|---|
| `EDGE_AUTHZ_LISTEN` | `:9191` | ext_authz gRPC listen address |
| `EDGE_AUTHZ_JWKS_URL` | auth's in-cluster `/.well-known/jwks.json` | key source |
| `EDGE_AUTHZ_EXPECTED_ISS` | `auth-service` | access-token issuer |
| `EDGE_AUTHZ_EXPECTED_AUD` | `airbnb-clients` | access-token audience |
| `EDGE_AUTHZ_SPICEDB_ADDR` | `spicedb.microservices:50051` | SpiceDB gRPC |
| `EDGE_AUTHZ_SPICEDB_TOKEN` | *(required)* | SpiceDB preshared key |
| `EDGE_AUTHZ_SPICEDB_INSECURE` | `true` | plaintext gRPC (local only) |
