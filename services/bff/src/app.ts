import { Hono } from "hono";
import { deleteCookie, getCookie, setCookie } from "hono/cookie";
import type { ContentfulStatusCode } from "hono/utils/http-status";
import type * as oidc from "openid-client";

import type { Config } from "./config";
import { issueCsrfToken, originAllowed, tokensMatch } from "./csrf";
import { buildAuthRedirect, exchangeCode } from "./oauth";
import type { SessionStore } from "./session";
import { log, observeRequests, tracedFetch } from "./telemetry";

const SID = "sid";
const CSRF = "csrf";

/** Everything the HTTP app needs, passed in so tests can run it without Redis or an IdP. */
export interface AppDeps {
  config: Config;
  conf: oidc.Configuration;
  store: SessionStore;
}

export function createApp({ config, conf, store }: AppDeps): Hono {
  const app = new Hono();
  app.use(observeRequests());
  app.onError((err, c) => {
    log("error", "unhandled error", { error: err.message, stack: err.stack });
    return c.text("Internal Server Error", 500);
  });

  function sessionCookieOpts() {
    return {
      httpOnly: true,
      secure: config.cookieSecure,
      sameSite: "Lax" as const,
      path: "/",
    };
  }

  // Kick off login: stash the PKCE/state/nonce server-side, redirect to the IdP.
  app.get("/login", async (c) => {
    const { url, verifier, state, nonce } = await buildAuthRedirect(
      conf,
      config,
    );
    await store.putAuthRequest(state, {
      verifier,
      nonce,
      redirectAfter: config.appUrl,
    });
    return c.redirect(url);
  });

  // IdP redirect target: exchange the code, open a server-side session, set the
  // opaque cookie. The browser never sees a token.
  app.get("/auth/callback", async (c) => {
    const state = c.req.query("state");
    if (!state) return c.text("missing state", 400);
    const authReq = await store.takeAuthRequest(state);
    if (!authReq) return c.text("unknown or expired state", 400);

    const tokens = await exchangeCode(conf, config, new URL(c.req.url), {
      verifier: authReq.verifier,
      nonce: authReq.nonce,
      state,
    });
    const sid = await store.createSession(tokens);

    setCookie(c, SID, sid, sessionCookieOpts());
    // Double-submit CSRF token: readable by the SPA, echoed back on writes.
    setCookie(c, CSRF, issueCsrfToken(), {
      secure: config.cookieSecure,
      sameSite: "Lax",
      path: "/",
    });
    return c.redirect(authReq.redirectAfter);
  });

  // Proxy the user's profile using the server-side access token.
  app.get("/api/me", async (c) => {
    const sid = getCookie(c, SID);
    const session = sid ? await store.getSession(sid) : null;
    if (!session) return c.json({ error: "not authenticated" }, 401);

    const res = await tracedFetch(`${config.authApiBase}/v1/users/me`, {
      headers: { Authorization: `Bearer ${session.accessToken}` },
    });

    // Propagate the upstream status, and only parse JSON when the body actually
    // is JSON. The edge (Envoy ext_authz / edge-authz) can deny with a plain-text
    // body like "forbidden" — blindly calling res.json() on that throws a
    // SyntaxError and turns a clean 403 into a BFF 500, which the SPA then reads
    // as "not logged in" and bounces back to login. Fail honestly instead.
    const contentType = res.headers.get("content-type") ?? "";
    const status = res.status as ContentfulStatusCode;
    if (contentType.includes("application/json")) {
      return c.json(await res.json(), status);
    }
    const body = await res.text();
    return c.json(
      { error: "upstream_error", status: res.status, body },
      status,
    );
  });

  // CSRF-protected logout: destroy the server-side session, clear cookies.
  app.post("/logout", async (c) => {
    const cookieToken = getCookie(c, CSRF) ?? "";
    const headerToken = c.req.header("x-csrf-token") ?? "";
    const okOrigin = originAllowed(
      c.req.header("origin") ?? null,
      c.req.header("referer") ?? null,
      config.appOrigin,
    );
    if (!okOrigin || !tokensMatch(cookieToken, headerToken)) {
      return c.json({ error: "csrf check failed" }, 403);
    }
    const sid = getCookie(c, SID);
    if (sid) await store.destroySession(sid);
    deleteCookie(c, SID, { path: "/" });
    deleteCookie(c, CSRF, { path: "/" });
    return c.body(null, 204);
  });

  app.get("/health", (c) => c.text("ok"));

  return app;
}
