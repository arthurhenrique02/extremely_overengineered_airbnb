package authz

import (
	"context"
	"errors"
	"testing"
)

// fakeChecker stands in for SpiceDB so the decision logic is tested in
// isolation (ticket 07: "allow/deny mapping with a fake SpiceDB client").
type fakeChecker struct {
	allow bool
	err   error
	gotR  Resource
	gotS  string
}

func (f *fakeChecker) Check(_ context.Context, subject string, r Resource) (bool, error) {
	f.gotS, f.gotR = subject, r
	return f.allow, f.err
}

func TestAuthorize_AllowsWhenCheckerAllows(t *testing.T) {
	fc := &fakeChecker{allow: true}
	a := NewAuthorizer(fc)

	allowed, err := a.Authorize(context.Background(), "demo-user-1", "GET", "/v1/users/demo-user-1")
	if err != nil {
		t.Fatalf("unexpected error: %v", err)
	}
	if !allowed {
		t.Fatal("expected allow")
	}
	if fc.gotS != "demo-user-1" || fc.gotR.ObjectID != "demo-user-1" || fc.gotR.Permission != "view" {
		t.Fatalf("checker called with subject=%q resource=%+v", fc.gotS, fc.gotR)
	}
}

func TestAuthorize_DeniesWhenCheckerDenies(t *testing.T) {
	a := NewAuthorizer(&fakeChecker{allow: false})

	allowed, err := a.Authorize(context.Background(), "someone-else", "GET", "/v1/users/demo-user-1")
	if err != nil {
		t.Fatalf("unexpected error: %v", err)
	}
	if allowed {
		t.Fatal("expected deny")
	}
}

// "/v1/users/me" is a self-alias: the account id is not literally "me" but the
// caller's own id (the JWT sub). The edge must resolve it to the subject before
// the SpiceDB check, so self-access checks account:<sub>#view (which the owner
// tuple grants) rather than a bogus account:"me" that no tuple grants.
func TestAuthorize_MeResolvesToSubject(t *testing.T) {
	fc := &fakeChecker{allow: true}
	a := NewAuthorizer(fc)

	sub := "11111111-1111-1111-1111-111111111111"
	allowed, err := a.Authorize(context.Background(), sub, "GET", "/v1/users/me")
	if err != nil {
		t.Fatalf("unexpected error: %v", err)
	}
	if !allowed {
		t.Fatal("expected allow")
	}
	if fc.gotR.ObjectID != sub {
		t.Fatalf("me must resolve to the subject: checker got ObjectID=%q, want %q", fc.gotR.ObjectID, sub)
	}
	if fc.gotR.Permission != "view" {
		t.Fatalf("GET must map to view, got %q", fc.gotR.Permission)
	}
}

// Resolution applies to writes on /me too: PUT /v1/users/me -> account:<sub>#edit.
func TestAuthorize_MeResolvesToSubjectForEdit(t *testing.T) {
	fc := &fakeChecker{allow: true}
	a := NewAuthorizer(fc)

	sub := "22222222-2222-2222-2222-222222222222"
	if _, err := a.Authorize(context.Background(), sub, "PUT", "/v1/users/me"); err != nil {
		t.Fatalf("unexpected error: %v", err)
	}
	if fc.gotR.ObjectID != sub || fc.gotR.Permission != "edit" {
		t.Fatalf("PUT /me: got resource=%+v, want ObjectID=%q perm=edit", fc.gotR, sub)
	}
}

// An unmapped path must fail closed (deny) without ever calling SpiceDB.
func TestAuthorize_UnmappedPathDeniesWithoutCheck(t *testing.T) {
	fc := &fakeChecker{allow: true}
	a := NewAuthorizer(fc)

	allowed, err := a.Authorize(context.Background(), "u1", "GET", "/health")
	if err == nil {
		t.Fatal("expected a mapping error")
	}
	if allowed {
		t.Fatal("unmapped path must deny")
	}
	if fc.gotS != "" {
		t.Fatal("SpiceDB must not be consulted for an unmapped path")
	}
}

// A checker error must surface as deny, never as a silent allow.
func TestAuthorize_CheckerErrorIsNotAllow(t *testing.T) {
	a := NewAuthorizer(&fakeChecker{err: errors.New("spicedb down")})

	allowed, err := a.Authorize(context.Background(), "u1", "GET", "/v1/users/u1")
	if err == nil {
		t.Fatal("expected the checker error to propagate")
	}
	if allowed {
		t.Fatal("a checker error must never allow")
	}
}
