// Package spicedb is the real authz.Checker: it calls SpiceDB's
// PermissionsService/CheckPermission over gRPC. Exercised via the
// Testcontainers integration test and in-cluster.
package spicedb

import (
	"context"
	"fmt"

	v1 "github.com/authzed/authzed-go/proto/authzed/api/v1"
	"github.com/authzed/authzed-go/v1"
	"github.com/authzed/grpcutil"
	"go.opentelemetry.io/contrib/instrumentation/google.golang.org/grpc/otelgrpc"
	"google.golang.org/grpc"
	"google.golang.org/grpc/credentials/insecure"

	"github.com/arthur/edge-authz/internal/authz"
)

// Client adapts SpiceDB to authz.Checker.
type Client struct {
	c *authzed.Client
}

// New dials SpiceDB with the preshared key. insecureConn uses plaintext gRPC +
// a bearer-over-insecure token (local kind only); production uses TLS.
func New(addr, token string, insecureConn bool) (*Client, error) {
	opts := []grpc.DialOption{grpc.WithStatsHandler(otelgrpc.NewClientHandler())}
	if insecureConn {
		opts = append(opts,
			grpc.WithTransportCredentials(insecure.NewCredentials()),
			grpcutil.WithInsecureBearerToken(token),
		)
	} else {
		creds, err := grpcutil.WithSystemCerts(grpcutil.VerifyCA)
		if err != nil {
			return nil, fmt.Errorf("system certs: %w", err)
		}
		opts = append(opts, creds, grpcutil.WithBearerToken(token))
	}
	c, err := authzed.NewClient(addr, opts...)
	if err != nil {
		return nil, fmt.Errorf("dial spicedb: %w", err)
	}
	return &Client{c: c}, nil
}

// Check calls CheckPermission with full consistency (correctness over latency
// for the tracer bullet; a zookie-based consistency model arrives in Fase 3).
func (c *Client) Check(ctx context.Context, subject string, r authz.Resource) (bool, error) {
	resp, err := c.c.CheckPermission(ctx, &v1.CheckPermissionRequest{
		Resource: &v1.ObjectReference{
			ObjectType: r.ObjectType,
			ObjectId:   r.ObjectID,
		},
		Permission: r.Permission,
		Subject: &v1.SubjectReference{
			Object: &v1.ObjectReference{ObjectType: "user", ObjectId: subject},
		},
		Consistency: &v1.Consistency{
			Requirement: &v1.Consistency_FullyConsistent{FullyConsistent: true},
		},
	})
	if err != nil {
		return false, fmt.Errorf("check permission: %w", err)
	}
	return resp.GetPermissionship() == v1.CheckPermissionResponse_PERMISSIONSHIP_HAS_PERMISSION, nil
}
