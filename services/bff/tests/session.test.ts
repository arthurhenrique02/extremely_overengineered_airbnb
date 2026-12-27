import { describe, expect, test } from "bun:test";
import { InMemorySessionStore } from "../src/session";

describe("InMemorySessionStore", () => {
  test("createSession returns an opaque id that round-trips", async () => {
    const store = new InMemorySessionStore();
    const sid = await store.createSession({
      accessToken: "a",
      refreshToken: "r",
    });
    expect(sid).toBeTruthy();
    const data = await store.getSession(sid);
    expect(data?.accessToken).toBe("a");
    expect(data?.refreshToken).toBe("r");
  });

  test("destroySession removes it", async () => {
    const store = new InMemorySessionStore();
    const sid = await store.createSession({
      accessToken: "a",
      refreshToken: "r",
    });
    await store.destroySession(sid);
    expect(await store.getSession(sid)).toBeNull();
  });

  test("auth requests are one-time (consumed on take)", async () => {
    const store = new InMemorySessionStore();
    await store.putAuthRequest("state1", {
      verifier: "v",
      nonce: "n",
      redirectAfter: "/",
    });
    const first = await store.takeAuthRequest("state1");
    expect(first?.verifier).toBe("v");
    expect(await store.takeAuthRequest("state1")).toBeNull(); // already consumed
  });
});
