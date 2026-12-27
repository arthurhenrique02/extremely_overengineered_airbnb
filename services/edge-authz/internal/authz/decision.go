package authz

import "context"

// Checker is the PDP boundary: given a subject and a resource, does the subject
// hold the permission? Implemented by internal/spicedb (gRPC CheckPermission),
// faked in tests. Returning (false, err) on failure lets the caller fail closed.
type Checker interface {
	Check(ctx context.Context, subject string, r Resource) (bool, error)
}

// Authorizer maps a request to a resource and asks the Checker. It is the pure
// decision core the ext_authz server delegates to.
type Authorizer struct {
	checker Checker
}

func NewAuthorizer(c Checker) *Authorizer {
	return &Authorizer{checker: c}
}

// Authorize returns whether subject may perform method on path. An unmapped
// path or a checker error both yield (false, err): the edge must fail closed,
// never silently allow.
func (a *Authorizer) Authorize(ctx context.Context, subject, method, path string) (bool, error) {
	r, err := ResourceFromPath(method, path)
	if err != nil {
		return false, err
	}
	// "/v1/users/me" is a self-alias: the account id is the caller, not the
	// literal "me". Resolve it to the JWT subject so self-access checks
	// account:<sub> (granted by the caller's owner tuple) instead of a bogus
	// account:"me" that no relationship grants. Done here (not in
	// ResourceFromPath) so the mapping stays a pure (method,path) function and
	// the subject is only known at this layer.
	if r.ObjectID == "me" {
		r.ObjectID = subject
	}
	allowed, err := a.checker.Check(ctx, subject, r)
	if err != nil {
		return false, err
	}
	return allowed, nil
}
