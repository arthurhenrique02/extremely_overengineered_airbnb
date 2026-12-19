// The web app talks ONLY to the BFF (same-origin in prod; proxied in dev —
// see vite.config.ts). It never sees a token; the BFF holds those server-side.

export interface Me {
  email: string;
  username: string;
}

export function readCookie(name: string): string | null {
  for (const part of document.cookie.split(";")) {
    const [k, ...v] = part.trim().split("=");
    if (k === name) return decodeURIComponent(v.join("="));
  }
  return null;
}

/** Current user via the BFF, or null if not authenticated (401). */
export async function getMe(): Promise<Me | null> {
  const res = await fetch("/api/me", { credentials: "include" });
  return res.ok ? ((await res.json()) as Me) : null;
}

/** CSRF-protected logout: echo the double-submit cookie in the header. */
export async function logout(): Promise<void> {
  await fetch("/logout", {
    method: "POST",
    credentials: "include",
    headers: { "x-csrf-token": readCookie("csrf") ?? "" },
  });
}
