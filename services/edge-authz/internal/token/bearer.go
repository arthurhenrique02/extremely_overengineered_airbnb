package token

import "strings"

// ExtractBearer pulls the token out of an Authorization header value. The
// scheme match is case-insensitive ("Bearer", "bearer"); a missing or
// non-bearer value yields "". Kept pure so it is unit-tested without the gRPC
// transport.
func ExtractBearer(authHeader string) string {
	const scheme = "bearer "
	if len(authHeader) < len(scheme) {
		return ""
	}
	if !strings.EqualFold(authHeader[:len(scheme)], scheme) {
		return ""
	}
	return strings.TrimSpace(authHeader[len(scheme):])
}
