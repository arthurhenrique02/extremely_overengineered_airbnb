# 0001. NodePort data-plane for the local kind edge (no LoadBalancer)

- **Status:** Accepted
- **Date:** 2026-12-22
- **Deciders:** project owner

## Context

The edge is Envoy Gateway (Gateway API). By default Envoy Gateway provisions its
**data-plane Service as `type: LoadBalancer`**. On a cloud that gets an external
IP from the cloud's load-balancer controller.

**kind has no LoadBalancer controller.** A `type: LoadBalancer` Service therefore
stays `EXTERNAL-IP <pending>` indefinitely, and the data-plane Service grabs
*random* nodePorts that never line up with kind's `extraPortMappings`
(`30080->8080`, `30443->8443` in `kind-config.yaml`). Result: nothing answers on
the host's `:8080` / `:8443`, and the Gateway may never reach `Programmed=True`.

Traffic still has to get from the host into the cluster. kind offers two routes:
a NodePort reachable via `extraPortMappings`, or an added LoadBalancer
implementation.

## Decision

Pin the Envoy **data-plane Service to `type: NodePort` with fixed nodePorts
`30080` (http) / `30443` (https)**, matching kind's `extraPortMappings`. This is
done with an `EnvoyProxy` resource
([`shared-infra/k8s/gateway/envoyproxy-kind.yaml`](../../../shared-infra/k8s/gateway/envoyproxy-kind.yaml)),
referenced by the GatewayClass via `parametersRef`. The bring-up scripts apply it
alongside the Gateway. **No load-balancer provider is installed.**

## Consequences

- **No extra controller.** Host `:8443` → kind node `:30443` → Envoy https
  listener. Laptop-simple; one fewer moving part than MetalLB / cloud-provider-kind.
- **The `EnvoyProxy` must be applied**, or the Service reverts to the
  LoadBalancer default and hangs pending — the GatewayClass `parametersRef`
  points at it. (This was an early bug: the script applied the GatewayClass but
  not the EnvoyProxy.)
- **Fixed nodePorts are kind-specific.** Prod uses a real LoadBalancer / cloud
  ingress; this `EnvoyProxy` is a local-only override, not shipped to prod
  overlays.
- An extra ClusterIP-only `:8443` port on the Service lets in-cluster clients use
  the **same** `:8443` origin as the browser (see ADR-0002). Keep an eye on its
  `targetPort` (Envoy's internal listener) across Envoy Gateway upgrades.

## Alternatives considered

- **MetalLB** — gives `LoadBalancer` Services a real IP on bare-metal/kind.
  Works, but adds a controller + address-pool config for no benefit on a
  single-node laptop cluster.
- **cloud-provider-kind** — the modern kind LB shim. Same verdict: extra moving
  part; NodePort + `extraPortMappings` already solves host ingress.
- **Leave the default LoadBalancer** — rejected: pending forever on kind.
