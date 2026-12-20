// Package token verifies auth's access JWTs offline against its JWKS.
//
// Deliberately stdlib-only (crypto/ed25519, crypto/rsa) — the verifier is on
// every edge request and is security-critical, so it carries no third-party
// JWT dependency. Supported algorithms match auth's discovery doc: EdDSA
// (Ed25519, default) and RS256.
package token

import (
	"crypto"
	"crypto/ed25519"
	"crypto/rsa"
	"crypto/sha256"
	"encoding/base64"
	"encoding/binary"
	"encoding/json"
	"errors"
	"fmt"
	"math/big"
	"strings"
	"time"
)

// Claims is the subset of the access token this service needs.
type Claims struct {
	Sub string
	Iss string
	Aud []string
	Exp int64
}

// Verifier validates tokens against a fixed key set and the expected iss/aud.
// Construct it once at startup from auth's JWKS; it is read-only thereafter.
type Verifier struct {
	keys        map[string]crypto.PublicKey // kid -> public key
	expectedIss string
	expectedAud string
	now         func() time.Time
}

type jwk struct {
	Kid string `json:"kid"`
	Kty string `json:"kty"`
	Crv string `json:"crv"`
	Alg string `json:"alg"`
	X   string `json:"x"` // OKP (Ed25519) public key
	N   string `json:"n"` // RSA modulus
	E   string `json:"e"` // RSA exponent
}

type jwks struct {
	Keys []jwk `json:"keys"`
}

// NewVerifierFromJWKS parses a JWKS document into a Verifier bound to the
// expected issuer and audience of auth's access tokens.
func NewVerifierFromJWKS(data []byte, expectedIss, expectedAud string) (*Verifier, error) {
	var set jwks
	if err := json.Unmarshal(data, &set); err != nil {
		return nil, fmt.Errorf("parse jwks: %w", err)
	}
	keys := make(map[string]crypto.PublicKey, len(set.Keys))
	for _, k := range set.Keys {
		pub, err := k.publicKey()
		if err != nil {
			return nil, fmt.Errorf("jwk %q: %w", k.Kid, err)
		}
		keys[k.Kid] = pub
	}
	if len(keys) == 0 {
		return nil, errors.New("jwks has no usable keys")
	}
	return &Verifier{
		keys:        keys,
		expectedIss: expectedIss,
		expectedAud: expectedAud,
		now:         time.Now,
	}, nil
}

func (k jwk) publicKey() (crypto.PublicKey, error) {
	switch k.Kty {
	case "OKP": // Ed25519
		if k.Crv != "Ed25519" {
			return nil, fmt.Errorf("unsupported OKP curve %q", k.Crv)
		}
		x, err := base64.RawURLEncoding.DecodeString(k.X)
		if err != nil {
			return nil, fmt.Errorf("decode x: %w", err)
		}
		if len(x) != ed25519.PublicKeySize {
			return nil, fmt.Errorf("bad Ed25519 key length %d", len(x))
		}
		return ed25519.PublicKey(x), nil
	case "RSA":
		n, err := base64.RawURLEncoding.DecodeString(k.N)
		if err != nil {
			return nil, fmt.Errorf("decode n: %w", err)
		}
		e, err := base64.RawURLEncoding.DecodeString(k.E)
		if err != nil {
			return nil, fmt.Errorf("decode e: %w", err)
		}
		if len(e) == 0 || len(e) > 8 {
			return nil, fmt.Errorf("bad RSA exponent length %d", len(e))
		}
		// e is big-endian; right-align into 8 bytes for binary.BigEndian.Uint64.
		eb := make([]byte, 8)
		copy(eb[8-len(e):], e)
		return &rsa.PublicKey{
			N: new(big.Int).SetBytes(n),
			E: int(binary.BigEndian.Uint64(eb)),
		}, nil
	default:
		return nil, fmt.Errorf("unsupported kty %q", k.Kty)
	}
}

type header struct {
	Alg string `json:"alg"`
	Kid string `json:"kid"`
}

// aud is a string-or-array; JSON unmarshals it into a normalized []string.
type audience []string

func (a *audience) UnmarshalJSON(b []byte) error {
	var one string
	if err := json.Unmarshal(b, &one); err == nil {
		*a = []string{one}
		return nil
	}
	var many []string
	if err := json.Unmarshal(b, &many); err != nil {
		return err
	}
	*a = many
	return nil
}

type rawClaims struct {
	Sub string   `json:"sub"`
	Iss string   `json:"iss"`
	Aud audience `json:"aud"`
	Exp int64    `json:"exp"`
}

// Verify checks the signature, then the registered claims (exp, iss, aud).
// It returns the Claims only when every check passes.
func (v *Verifier) Verify(tokenStr string) (*Claims, error) {
	parts := strings.Split(tokenStr, ".")
	if len(parts) != 3 {
		return nil, errors.New("malformed token: want 3 segments")
	}
	hdrJSON, err := base64.RawURLEncoding.DecodeString(parts[0])
	if err != nil {
		return nil, fmt.Errorf("decode header: %w", err)
	}
	var hdr header
	if err := json.Unmarshal(hdrJSON, &hdr); err != nil {
		return nil, fmt.Errorf("parse header: %w", err)
	}
	key, ok := v.keys[hdr.Kid]
	if !ok {
		return nil, fmt.Errorf("unknown kid %q", hdr.Kid)
	}
	sig, err := base64.RawURLEncoding.DecodeString(parts[2])
	if err != nil {
		return nil, fmt.Errorf("decode signature: %w", err)
	}
	signingInput := []byte(parts[0] + "." + parts[1])
	if err := verifySignature(hdr.Alg, key, signingInput, sig); err != nil {
		return nil, err
	}

	payloadJSON, err := base64.RawURLEncoding.DecodeString(parts[1])
	if err != nil {
		return nil, fmt.Errorf("decode payload: %w", err)
	}
	var rc rawClaims
	if err := json.Unmarshal(payloadJSON, &rc); err != nil {
		return nil, fmt.Errorf("parse claims: %w", err)
	}
	if err := v.validateClaims(rc); err != nil {
		return nil, err
	}
	return &Claims{Sub: rc.Sub, Iss: rc.Iss, Aud: rc.Aud, Exp: rc.Exp}, nil
}

func verifySignature(alg string, key crypto.PublicKey, signingInput, sig []byte) error {
	switch alg {
	case "EdDSA":
		pub, ok := key.(ed25519.PublicKey)
		if !ok {
			return errors.New("alg EdDSA but key is not Ed25519")
		}
		if !ed25519.Verify(pub, signingInput, sig) {
			return errors.New("signature verification failed")
		}
		return nil
	case "RS256":
		pub, ok := key.(*rsa.PublicKey)
		if !ok {
			return errors.New("alg RS256 but key is not RSA")
		}
		digest := sha256.Sum256(signingInput)
		if err := rsa.VerifyPKCS1v15(pub, crypto.SHA256, digest[:], sig); err != nil {
			return fmt.Errorf("signature verification failed: %w", err)
		}
		return nil
	default:
		return fmt.Errorf("unsupported alg %q", alg)
	}
}

func (v *Verifier) validateClaims(rc rawClaims) error {
	if rc.Sub == "" {
		return errors.New("missing sub")
	}
	if rc.Iss != v.expectedIss {
		return fmt.Errorf("issuer mismatch: got %q want %q", rc.Iss, v.expectedIss)
	}
	if rc.Exp == 0 || v.now().Unix() >= rc.Exp {
		return errors.New("token expired")
	}
	for _, a := range rc.Aud {
		if a == v.expectedAud {
			return nil
		}
	}
	return fmt.Errorf("audience mismatch: %v does not contain %q", []string(rc.Aud), v.expectedAud)
}
