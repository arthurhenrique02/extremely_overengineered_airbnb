package token

import "testing"

func TestExtractBearer(t *testing.T) {
	cases := map[string]string{
		"Bearer abc.def.ghi": "abc.def.ghi",
		"bearer abc":         "abc", // case-insensitive scheme
		"Bearer   padded  ":  "padded",
		"":                   "",
		"Basic xyz":          "", // wrong scheme
		"abc.def.ghi":        "", // no scheme
		"Bearer":             "", // scheme only, no token
	}
	for in, want := range cases {
		if got := ExtractBearer(in); got != want {
			t.Errorf("ExtractBearer(%q) = %q, want %q", in, got, want)
		}
	}
}
