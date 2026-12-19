import { randomBytes } from "node:crypto";

import { base64url } from "./pkce";

/** Server-side tokens for one logged-in browser session (never sent to the browser). */
export interface SessionData {
  accessToken: string;
  refreshToken: string;
  idToken?: string;
}

/** Transient state for an in-flight authorization-code request, keyed by `state`. */
export interface AuthRequest {
  verifier: string;
  nonce: string;
  redirectAfter: string;
}

/**
 * Server-side session + auth-request store. The browser only ever holds the
 * opaque session id (in an HttpOnly cookie); tokens live here (ADR token-handler).
 */
export interface SessionStore {
  createSession(data: SessionData): Promise<string>;
  getSession(sid: string): Promise<SessionData | null>;
  destroySession(sid: string): Promise<void>;
  putAuthRequest(state: string, req: AuthRequest): Promise<void>;
  /** One-time read: consumes the entry so a `state` can't be replayed. */
  takeAuthRequest(state: string): Promise<AuthRequest | null>;
}

function newId(): string {
  return base64url(randomBytes(32));
}

/** In-memory store for tests / local dev. Production uses the Redis adapter. */
export class InMemorySessionStore implements SessionStore {
  private sessions = new Map<string, SessionData>();
  private authReqs = new Map<string, AuthRequest>();

  async createSession(data: SessionData): Promise<string> {
    const sid = newId();
    this.sessions.set(sid, { ...data });
    return sid;
  }

  async getSession(sid: string): Promise<SessionData | null> {
    return this.sessions.get(sid) ?? null;
  }

  async destroySession(sid: string): Promise<void> {
    this.sessions.delete(sid);
  }

  async putAuthRequest(state: string, req: AuthRequest): Promise<void> {
    this.authReqs.set(state, { ...req });
  }

  async takeAuthRequest(state: string): Promise<AuthRequest | null> {
    const req = this.authReqs.get(state) ?? null;
    if (req) this.authReqs.delete(state);
    return req;
  }
}
