import { Redis } from "ioredis";

import { createApp } from "./app";
import { loadConfig } from "./config";
import { discover } from "./oauth";
import { RedisSessionStore } from "./redisSession";
import { startTelemetry } from "./telemetry";

startTelemetry();
const config = loadConfig();
const conf = await discover(config);
const store = new RedisSessionStore(new Redis(config.redisUrl));

const app = createApp({ config, conf, store });

export default { port: config.port, fetch: app.fetch };
