//go:build integration

// Integration test for the real SpiceDB Checker. Docker-gated: run with
//
//	go test -tags integration ./internal/spicedb/...
//
// It is excluded from the default build so the offline unit run
// (go test ./internal/token/... ./internal/authz/...) needs no Docker and no
// authzed/testcontainers modules. Spike-then-stabilize (§12.1, new tech).
package spicedb

import (
	"context"
	"testing"
	"time"

	v1 "github.com/authzed/authzed-go/proto/authzed/api/v1"
	"github.com/authzed/authzed-go/v1"
	"github.com/authzed/grpcutil"
	"github.com/testcontainers/testcontainers-go"
	"github.com/testcontainers/testcontainers-go/wait"
	"google.golang.org/grpc"
	"google.golang.org/grpc/credentials/insecure"

	"github.com/arthur/edge-authz/internal/authz"
)

const schemaZed = `
definition user {}
definition account {
	relation owner: user
	relation admin: user
	permission view = owner + admin
	permission edit = owner + admin
}
`

func TestCheck_OwnerAllowed_OtherDenied(t *testing.T) {
	ctx := context.Background()
	const token = "test-key"

	container, err := testcontainers.GenericContainer(ctx, testcontainers.GenericContainerRequest{
		ContainerRequest: testcontainers.ContainerRequest{
			Image:        "authzed/spicedb:latest",
			Cmd:          []string{"serve", "--grpc-preshared-key", token, "--datastore-engine", "memory"},
			ExposedPorts: []string{"50051/tcp"},
			WaitingFor:   wait.ForLog("grpc server started serving").WithStartupTimeout(60 * time.Second),
		},
		Started: true,
	})
	if err != nil {
		t.Fatalf("start spicedb: %v", err)
	}
	t.Cleanup(func() { _ = container.Terminate(ctx) })

	host, _ := container.Host(ctx)
	port, _ := container.MappedPort(ctx, "50051")
	addr := host + ":" + port.Port()

	// Seed schema + relationship directly with the authzed client.
	raw, err := authzed.NewClient(addr,
		grpc.WithTransportCredentials(insecure.NewCredentials()),
		grpcutil.WithInsecureBearerToken(token),
	)
	if err != nil {
		t.Fatalf("authzed client: %v", err)
	}
	if _, err := raw.WriteSchema(ctx, &v1.WriteSchemaRequest{Schema: schemaZed}); err != nil {
		t.Fatalf("write schema: %v", err)
	}
	if _, err := raw.WriteRelationships(ctx, &v1.WriteRelationshipsRequest{
		Updates: []*v1.RelationshipUpdate{{
			Operation: v1.RelationshipUpdate_OPERATION_TOUCH,
			Relationship: &v1.Relationship{
				Resource: &v1.ObjectReference{ObjectType: "account", ObjectId: "u1"},
				Relation: "owner",
				Subject:  &v1.SubjectReference{Object: &v1.ObjectReference{ObjectType: "user", ObjectId: "u1"}},
			},
		}},
	}); err != nil {
		t.Fatalf("write relationship: %v", err)
	}

	// Exercise the production Checker.
	client, err := New(addr, token, true)
	if err != nil {
		t.Fatalf("checker: %v", err)
	}
	viewAccount := authz.Resource{ObjectType: "account", ObjectID: "u1", Permission: "view"}

	allowed, err := client.Check(ctx, "u1", viewAccount)
	if err != nil || !allowed {
		t.Fatalf("owner should view own account: allowed=%v err=%v", allowed, err)
	}
	denied, err := client.Check(ctx, "someone-else", viewAccount)
	if err != nil {
		t.Fatalf("check other: %v", err)
	}
	if denied {
		t.Fatal("non-owner must be denied")
	}
}
