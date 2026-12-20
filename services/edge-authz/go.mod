module github.com/arthur/edge-authz

go 1.24

// NOTE: these deps are not in the local module cache, so `go.sum` cannot be
// generated offline. Run `go mod tidy` (CI, or locally with network) before
// `go build ./...`. The pure packages (internal/token, internal/authz) import
// only the stdlib and test without any of these.
require (
	github.com/authzed/authzed-go v1.1.0
	github.com/authzed/grpcutil v0.0.0-20240123194739-2ea1e3d2d98b
	github.com/envoyproxy/go-control-plane/envoy v1.32.4
	github.com/testcontainers/testcontainers-go v0.34.0
	google.golang.org/genproto/googleapis/rpc v0.0.0-20241223144023-3abc09e42ca8
	google.golang.org/grpc v1.69.4
)
