package authz

import "testing"

func TestResourceFromPath_UserRead(t *testing.T) {
	r, err := ResourceFromPath("GET", "/v1/users/demo-user-1")
	if err != nil {
		t.Fatalf("unexpected error: %v", err)
	}
	if r.ObjectType != "account" || r.ObjectID != "demo-user-1" {
		t.Fatalf("object = %s:%s, want account:demo-user-1", r.ObjectType, r.ObjectID)
	}
	if r.Permission != "view" {
		t.Fatalf("permission = %q, want view", r.Permission)
	}
}

func TestResourceFromPath_WriteMapsToEdit(t *testing.T) {
	for _, m := range []string{"PUT", "PATCH", "DELETE"} {
		r, err := ResourceFromPath(m, "/v1/users/u1")
		if err != nil {
			t.Fatalf("%s: unexpected error: %v", m, err)
		}
		if r.Permission != "edit" {
			t.Fatalf("%s: permission = %q, want edit", m, r.Permission)
		}
	}
}

func TestResourceFromPath_StripsQueryAndTrailingSlash(t *testing.T) {
	r, err := ResourceFromPath("GET", "/v1/users/u1/?foo=bar")
	if err != nil {
		t.Fatalf("unexpected error: %v", err)
	}
	if r.ObjectID != "u1" {
		t.Fatalf("object id = %q, want u1", r.ObjectID)
	}
}

func TestResourceFromPath_UnmappedPathIsError(t *testing.T) {
	// No mapping rule -> explicit error, so the caller can fail closed (deny).
	for _, p := range []string{"/v1/users", "/v1/users/", "/health", "/v1/listings/1"} {
		if _, err := ResourceFromPath("GET", p); err == nil {
			t.Fatalf("path %q: expected no-mapping error, got nil", p)
		}
	}
}
