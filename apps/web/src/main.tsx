import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import { App } from "./App";
import { startTracing } from "./telemetry";

// Only the built app runs behind the gateway, where the collector is reachable.
if (import.meta.env.PROD) startTracing();

const root = document.getElementById("root");
if (!root) throw new Error("#root not found");

createRoot(root).render(
  <StrictMode>
    <App />
  </StrictMode>,
);
