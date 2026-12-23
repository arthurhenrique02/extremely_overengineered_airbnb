# Fase 1 kind — troubleshooting & gotchas

Hard-won notes from bringing the full stack up in local kind. Each entry is
**symptom → cause → fix**. Companion to [`fase-1-kind-bringup.md`](fase-1-kind-bringup.md);
the two durable decisions behind several of these have ADRs under
[`edge/adr/`](edge/adr/README.md).

> **Rule zero: pin the context.** Most of the pain below traces back to bare
> `kubectl`/`helm` hitting the wrong cluster. Always target kind explicitly —
> `kubectl --context kind-airbnb …`, `helm … --kube-context kind-airbnb`,
> `kind … --name airbnb` — or `kubectl config use-context kind-airbnb` first.
> See [[edge/adr]] and the memory note. The bring-up scripts already pin every
> call; keep that invariant for anything new.

---

## 1. Commands/installs hit the wrong (AWS/EKS) cluster

**Symptom.** `kubectl describe gateway …` → *"the server doesn't have a resource
type 'gateway'"*; `envoy-gateway-system` empty; pods try to pull images from
ECR/EKS; or an unexplained install "worked" but nothing is in kind.

**Cause.** The machine's **default kubecontext is another project's EKS cluster.**
Bare `kubectl`/`helm` use the current context. An unpinned `helm install` for
Envoy Gateway installs into **AWS**, leaving kind empty — and `kubectl get …`
describes AWS, not kind.

**Fix.**
```powershell
kubectl config current-context           # is it kind-airbnb?
kubectl config use-context kind-airbnb    # switch for manual work
# verify nothing of ours leaked into the other cluster:
helm list -A --kube-context <aws-context>
kubectl --context <aws-context> get crd | findstr "gateway.envoyproxy.io"
```
The scripts pin `kubectl` (wrapper) **and** `helm` (`--kube-context`). If you
ever see Gateway/Envoy objects in the AWS cluster, that was an old unpinned run —
`helm uninstall eg --kube-context <aws-context> -n envoy-gateway-system` (leave
the generic `gateway.networking.k8s.io` CRDs if that cluster uses them).

---

## 2. `https://auth.airbnb.local:8443/` → "can't reach this site"

**Symptom.** Browser can't connect at all; nothing answers on :8443.

**Causes & fixes**, in order:

1. **Envoy Gateway not installed in kind** (usually gotcha #1). Confirm pinned:
   ```powershell
   kubectl --context kind-airbnb get pods -n envoy-gateway-system
   kubectl --context kind-airbnb get crd | findstr "gateway"
   ```
   Empty → re-run the pinned bring-up (installs the controller + CRDs into kind).

2. **Data-plane Service is `LoadBalancer` (pending).** kind has **no**
   LoadBalancer provider, and Envoy Gateway defaults the data-plane Service to
   `type: LoadBalancer` → `EXTERNAL-IP <pending>` forever, with random nodePorts
   that never match kind's `extraPortMappings` (30080/30443). Fix: the
   `EnvoyProxy` in [`gateway/envoyproxy-kind.yaml`](../shared-infra/k8s/gateway/envoyproxy-kind.yaml)
   pins the Service to `NodePort` 30080/30443, referenced by the GatewayClass's
   `parametersRef`. **It must be applied** (the bring-up now does):
   ```powershell
   kubectl get svc -n envoy-gateway-system -l gateway.envoyproxy.io/owning-gateway-name=edge -o yaml
   # want: type: NodePort, and port 443 -> nodePort: 30443
   ```
   See [`edge/adr/0001-nodeport-edge-for-kind.md`](edge/adr/0001-nodeport-edge-for-kind.md).
   **No load balancer is needed** — NodePort + `extraPortMappings` is the path.

3. **Gateway `Programmed=False`.** `kubectl describe gateway edge -n microservices`
   → look at Conditions. A bad listener (e.g. missing `edge-tls` secret) or an
   invalid EnvoyProxy Service patch keeps it from programming.

---

## 3. Login → `{"error":"invalid_request","error_description":"redirect_uri not registered"}`

**Symptom.** The gateway routes fine (the request reaches `/oauth2/authorize`),
but auth rejects the `redirect_uri` even though the BFF's env and auth's
`AUTH_BFF_REDIRECT_URIS` both look correct.

**Cause.** Auth validates `redirect_uri` against the **seeded `clients` row in
the database**, not the env var. The seed (`_seed_bff_client`) used to be
**insert-once**: it skipped an existing client, so a changed `bff_redirect_uris`
(adding the kind-gateway callback) never reached the stored row. `printenv`
showed the new value; the DB row kept the old single callback.

**Fix.** Code: the seed is now a real **upsert** (updates `redirect_uris` on an
existing client). For a cluster already holding a stale row:
```powershell
# see the stale value:
kubectl -n microservices exec cockroachdb-0 -- cockroach sql --insecure -d auth_db -e "SELECT client_id, redirect_uris FROM clients;"
# quickest unblock (no rebuild): correct the row in place
kubectl -n microservices exec cockroachdb-0 -- cockroach sql --insecure -d auth_db -e "UPDATE clients SET redirect_uris = ARRAY['https://auth.airbnb.local:8443/auth/callback','http://localhost:3000/auth/callback'] WHERE client_id='bff';"
# OR rebuild auth with the upsert fix so it self-heals on restart:
#   docker build -t auth-service:dev -f services/auth/infra/docker/Dockerfile services/auth
#   kind load docker-image auth-service:dev --name airbnb
#   kubectl -n microservices rollout restart deploy/auth-service
```
**Lesson:** a ConfigMap/env change does **not** restart a pod, and even a restart
won't change data already seeded into the DB — the row is the source of truth.

---

## 4. OIDC issuer must be ONE host, resolvable on both sides

**Symptom.** Discovery fails at BFF startup, or `id_token` is rejected
(`OAUTH_JWT_CLAIM_COMPARISON_FAILED` / issuer mismatch), when the BFF and browser
disagree about the issuer URL.

**Cause.** OIDC requires the issuer URL to be the **same string** for discovery,
the browser's `authorization_endpoint`, and `id_token.iss`. In kind that URL has
to resolve from two places — the browser (host) and the BFF (pod).

**Fix / design.** One issuer: `https://auth.airbnb.local:8443` (the external
gateway host). Set on **all three**: auth `AUTH_OIDC_ISSUER`, BFF `BFF_ISSUER`,
and the browser. Resolution:
- browser → `/etc/hosts`: `127.0.0.1 auth.airbnb.local`
- in-kind BFF → `hostAliases` patched to the Envoy data-plane Service ClusterIP
  (the bring-up resolves it and patches the Deployment)

Full rationale: [`edge/adr/0002-single-oidc-issuer-across-kind-boundary.md`](edge/adr/0002-single-oidc-issuer-across-kind-boundary.md).
Dev-only concessions on this path: self-signed edge cert →
`NODE_TLS_REJECT_UNAUTHORIZED=0` on the BFF; `BFF_COOKIE_SECURE=true` (HTTPS now).

---

## 5. In-cluster services aren't reachable from the host (and shouldn't need to be)

**Symptom.** A **host** process (local BFF) can't reach `redis.microservices:6379`
or `auth-service.microservices:8000`.

**Cause.** Those are **cluster-internal**: ClusterIP + cluster DNS, only routable
inside the cluster. kind publishes **only** the gateway NodePort (8080/8443) to
the host; nothing else crosses the boundary.

**Fix — depends on where the client runs:**
- **BFF in kind** (the opt-A default): reaches `redis.microservices:6379` and auth
  directly, pod-to-pod. **Nothing to expose.** This is the intended setup.
- **BFF on the host** (decoupled): bridge with a tunnel
  (`kubectl port-forward svc/redis 6379:6379`) or a local Redis container, and
  point the BFF at the **gateway** (`https://auth.airbnb.local:8443`), not the
  cluster-internal names. See the decoupled `.env` in
  [`fase-1-kind-bringup.md`](fase-1-kind-bringup.md).

**Lesson:** if you find yourself port-forwarding to make a service reachable, ask
whether the client should just run **in** the cluster instead.

---

## Full verify (after a clean bring-up, on the kind context)

```powershell
kubectl get pods -n microservices                                   # all Running
kubectl get pods -n envoy-gateway-system                            # controller + data-plane
kubectl get svc -n envoy-gateway-system -l gateway.envoyproxy.io/owning-gateway-name=edge -o yaml  # NodePort 30080/30443
kubectl get gateway edge -n microservices                           # PROGRAMMED True
curl.exe -vk https://localhost:8443/health/ready                    # 200 (bypasses DNS)
# then, with 127.0.0.1 auth.airbnb.local in hosts:
#   open https://auth.airbnb.local:8443/  -> web -> login -> protected view
```
