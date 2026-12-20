/** Runtime config from the environment. Nothing secret is hardcoded. */
export interface Config {
  port: number;
  issuer: string; // auth OIDC issuer (discovery base)
  authApiBase: string; // where the BFF calls auth APIs (the edge gateway)
  clientId: string;
  clientSecret: string;
  redirectUri: string; // the BFF's own /auth/callback, registered on the client
  appUrl: string; // where to send the browser after login
  appOrigin: string; // allowed Origin for CSRF checks
  redisUrl: string;
  cookieSecure: boolean;
  allowInsecureHttp: boolean; // opt-in for plain-HTTP OIDC — local dev only
}

function required(name: string): string {
  const v = process.env[name];
  if (!v) throw new Error(`missing required env ${name}`);
  return v;
}

export function loadConfig(): Config {
  return {
    port: Number(process.env.PORT ?? 3000),
    issuer: process.env.BFF_ISSUER ?? "http://localhost:8000",
    authApiBase: process.env.BFF_AUTH_API_BASE ?? "http://localhost:8000",
    clientId: process.env.BFF_CLIENT_ID ?? "bff",
    clientSecret: required("BFF_CLIENT_SECRET"),
    redirectUri:
      process.env.BFF_REDIRECT_URI ?? "http://localhost:3000/auth/callback",
    appUrl: process.env.BFF_APP_URL ?? "http://localhost:5173",
    appOrigin: process.env.BFF_APP_ORIGIN ?? "http://localhost:5173",
    redisUrl: process.env.BFF_REDIS_URL ?? "redis://localhost:6379",
    cookieSecure: (process.env.BFF_COOKIE_SECURE ?? "false") === "true",
    allowInsecureHttp: (process.env.BFF_ALLOW_INSECURE ?? "false") === "true",
  };
}
