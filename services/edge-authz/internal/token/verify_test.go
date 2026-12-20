package token

import (
	"crypto/ed25519"
	"crypto/rand"
	"encoding/base64"
	"encoding/json"
	"testing"
	"time"
)

// --- helpers: sign a JWT with Ed25519 and publish the key as a JWKS ---

func b64(b []byte) string { return base64.RawURLEncoding.EncodeToString(b) }

func signEdDSA(t *testing.T, priv ed25519.PrivateKey, kid string, claims map[string]any) string {
	t.Helper()
	header := map[string]any{"alg": "EdDSA", "typ": "JWT", "kid": kid}
	hb, _ := json.Marshal(header)
	cb, _ := json.Marshal(claims)
	signingInput := b64(hb) + "." + b64(cb)
	sig := ed25519.Sign(priv, []byte(signingInput))
	return signingInput + "." + b64(sig)
}

func jwksFor(kid string, pub ed25519.PublicKey) []byte {
	jwks := map[string]any{"keys": []map[string]any{{
		"kty": "OKP", "crv": "Ed25519", "kid": kid, "alg": "EdDSA", "x": b64(pub),
	}}}
	b, _ := json.Marshal(jwks)
	return b
}

func newEdKeyAndVerifier(t *testing.T, kid, iss, aud string) (ed25519.PrivateKey, *Verifier) {
	t.Helper()
	pub, priv, err := ed25519.GenerateKey(rand.Reader)
	if err != nil {
		t.Fatalf("keygen: %v", err)
	}
	v, err := NewVerifierFromJWKS(jwksFor(kid, pub), iss, aud)
	if err != nil {
		t.Fatalf("verifier: %v", err)
	}
	// Pin the clock so exp checks are deterministic.
	v.now = func() time.Time { return time.Unix(1_000_000, 0) }
	return priv, v
}

func validClaims(sub string) map[string]any {
	return map[string]any{
		"sub": sub,
		"iss": "auth-service",
		"aud": "airbnb-clients",
		"exp": 1_000_900, // 900s after the pinned clock
		"iat": 1_000_000,
	}
}

// --- tests ---

func TestVerify_EdDSA_HappyPath(t *testing.T) {
	priv, v := newEdKeyAndVerifier(t, "dev-key-1", "auth-service", "airbnb-clients")
	tok := signEdDSA(t, priv, "dev-key-1", validClaims("user-123"))

	claims, err := v.Verify(tok)
	if err != nil {
		t.Fatalf("expected valid token, got %v", err)
	}
	if claims.Sub != "user-123" {
		t.Fatalf("sub = %q, want user-123", claims.Sub)
	}
}

func TestVerify_RejectsExpired(t *testing.T) {
	priv, v := newEdKeyAndVerifier(t, "dev-key-1", "auth-service", "airbnb-clients")
	c := validClaims("user-123")
	c["exp"] = 999_999 // 1s before the pinned clock
	tok := signEdDSA(t, priv, "dev-key-1", c)

	if _, err := v.Verify(tok); err == nil {
		t.Fatal("expected expired-token error, got nil")
	}
}

func TestVerify_RejectsWrongIssuer(t *testing.T) {
	priv, v := newEdKeyAndVerifier(t, "dev-key-1", "auth-service", "airbnb-clients")
	c := validClaims("user-123")
	c["iss"] = "evil"
	tok := signEdDSA(t, priv, "dev-key-1", c)

	if _, err := v.Verify(tok); err == nil {
		t.Fatal("expected issuer-mismatch error, got nil")
	}
}

func TestVerify_RejectsWrongAudience(t *testing.T) {
	priv, v := newEdKeyAndVerifier(t, "dev-key-1", "auth-service", "airbnb-clients")
	c := validClaims("user-123")
	c["aud"] = "some-other-api"
	tok := signEdDSA(t, priv, "dev-key-1", c)

	if _, err := v.Verify(tok); err == nil {
		t.Fatal("expected audience-mismatch error, got nil")
	}
}

func TestVerify_RejectsTamperedSignature(t *testing.T) {
	priv, v := newEdKeyAndVerifier(t, "dev-key-1", "auth-service", "airbnb-clients")
	tok := signEdDSA(t, priv, "dev-key-1", validClaims("user-123"))
	// Flip the last char of the signature segment.
	tampered := tok[:len(tok)-1]
	if tok[len(tok)-1] == 'A' {
		tampered += "B"
	} else {
		tampered += "A"
	}

	if _, err := v.Verify(tampered); err == nil {
		t.Fatal("expected signature-verification error, got nil")
	}
}

func TestVerify_RejectsUnknownKid(t *testing.T) {
	priv, v := newEdKeyAndVerifier(t, "dev-key-1", "auth-service", "airbnb-clients")
	tok := signEdDSA(t, priv, "some-other-kid", validClaims("user-123"))

	if _, err := v.Verify(tok); err == nil {
		t.Fatal("expected unknown-kid error, got nil")
	}
}

// aud may be a single string or an array; both must be honored.
func TestVerify_AcceptsAudienceArray(t *testing.T) {
	priv, v := newEdKeyAndVerifier(t, "dev-key-1", "auth-service", "airbnb-clients")
	c := validClaims("user-123")
	c["aud"] = []string{"other", "airbnb-clients"}
	tok := signEdDSA(t, priv, "dev-key-1", c)

	if _, err := v.Verify(tok); err != nil {
		t.Fatalf("expected array-aud to pass, got %v", err)
	}
}
