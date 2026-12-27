// Package authz maps an HTTP request to a SpiceDB permission check and turns
// the result into an allow/deny decision. It holds no transport or SpiceDB
// wiring — that lives in internal/spicedb and internal/server — so the mapping
// and decision rules are unit-tested with a fake checker.
package authz

import (
	"fmt"
	"strings"
)

// Resource is a SpiceDB object + the permission to check on it.
type Resource struct {
	ObjectType string
	ObjectID   string
	Permission string
}

// ResourceFromPath maps (method, path) to the resource whose permission gates
// the request. Only the routes the edge actually protects are mapped; anything
// else returns an error so the caller fails closed.
//
// Fase 1 protects exactly one route family:
//
//	GET    /v1/users/{id}  -> account:{id}#view
//	PUT|PATCH|DELETE .../{id} -> account:{id}#edit
//
// The account id equals the user id (self-ownership). Fase 2 resources
// (listing, …) extend this map in one place.
func ResourceFromPath(method, path string) (Resource, error) {
	clean := path
	if i := strings.IndexByte(clean, '?'); i >= 0 {
		clean = clean[:i]
	}
	clean = strings.TrimRight(clean, "/")

	const prefix = "/v1/users/"
	if !strings.HasPrefix(clean, prefix) {
		return Resource{}, fmt.Errorf("no authz mapping for %s %s", method, path)
	}
	id := strings.TrimPrefix(clean, prefix)
	if id == "" || strings.Contains(id, "/") {
		// Collection (/v1/users) or sub-resource — not mapped in Fase 1.
		return Resource{}, fmt.Errorf("no authz mapping for %s %s", method, path)
	}

	perm := "view"
	switch strings.ToUpper(method) {
	case "GET", "HEAD":
		perm = "view"
	case "PUT", "PATCH", "DELETE", "POST":
		perm = "edit"
	}
	return Resource{ObjectType: "account", ObjectID: id, Permission: perm}, nil
}
