import { randomBytes } from "node:crypto";

import type { Redis } from "ioredis";

import { base64url } from "./pkce";
import type { AuthRequest, SessionData, SessionStore } from "./session";

/**
 * Redis-backed SessionStore (production). Sessions and in-flight auth requests
 * carry TTLs so abandoned flows and idle sessions expire on their own.
 */
export class RedisSessionStore implements SessionStore {
  constructor(
    private readonly redis: Redis,
    private readonly sessionTtlSeconds = 60 * 60 * 24 * 14, // 14d (refresh TTL)
    private readonly authReqTtlSeconds = 300, // 5 min to finish the redirect
  ) {}

  private sessionKey(sid: string): string {
    return `bff:session:${sid}`;
  }
  private authKey(state: string): string {
    return `bff:authreq:${state}`;
  }

  async createSession(data: SessionData): Promise<string> {
    const sid = base64url(randomBytes(32));
    await this.redis.set(
      this.sessionKey(sid),
      JSON.stringify(data),
      "EX",
      this.sessionTtlSeconds,
    );
    return sid;
  }

  async getSession(sid: string): Promise<SessionData | null> {
    const raw = await this.redis.get(this.sessionKey(sid));
    return raw ? (JSON.parse(raw) as SessionData) : null;
  }

  async destroySession(sid: string): Promise<void> {
    await this.redis.del(this.sessionKey(sid));
  }

  async putAuthRequest(state: string, req: AuthRequest): Promise<void> {
    await this.redis.set(
      this.authKey(state),
      JSON.stringify(req),
      "EX",
      this.authReqTtlSeconds,
    );
  }

  async takeAuthRequest(state: string): Promise<AuthRequest | null> {
    // GETDEL = atomic one-time read (no replay of a `state`).
    const raw = await this.redis.getdel(this.authKey(state));
    return raw ? (JSON.parse(raw) as AuthRequest) : null;
  }
}
