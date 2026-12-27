#!/usr/bin/env bash
# Fase 1 — bring up the FULL stack in local kind (opt A): Cockroach, auth, Envoy
# Gateway, SpiceDB, edge-authz, and the client tier (Redis + BFF + web), all
# behind one edge origin (https://auth.airbnb.local:8443). Idempotent.
#
# Decouple: pass --client-local to skip Redis/BFF/web (and their routes) so you
# run them on the host; the in-cluster infra still comes up. See
# docs/fase-1-kind-bringup.md.
#
# Prereqs: docker, kind, kubectl, helm, openssl, go, bun, npm. Run from the repo
# root:  ./shared-infra/scripts/kind-up.sh  [--client-local]
set -euo pipefail

CLIENT_LOCAL=0
[[ "${1:-}" == "--client-local" ]] && CLIENT_LOCAL=1

CLUSTER="airbnb"
NS="microservices"
CTX="kind-$CLUSTER"
ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
cd "$ROOT"

k() { kubectl --context "$CTX" "$@"; }

echo "==> kind cluster '$CLUSTER'"
if ! kind get clusters | grep -qx "$CLUSTER"; then
  kind create cluster --name "$CLUSTER" --config shared-infra/k8s/kind/kind-config.yaml
else
  echo "    already exists"
fi
kubectl config get-contexts -o name | grep -qx "$CTX" \
  || { echo "kube context '$CTX' not found"; exit 1; }

echo "==> namespace + shared RBAC"
k apply -f shared-infra/k8s/namespace.yaml
k apply -f shared-infra/k8s/microservices-rbac.yaml

echo "==> CockroachDB (single-node, insecure)"
k apply -f shared-infra/k8s/cockroach/cockroach.yaml
k -n "$NS" rollout status statefulset/cockroachdb --timeout=180s
echo "==> create auth_db"
k -n "$NS" exec cockroachdb-0 -- cockroach sql --insecure -e 'CREATE DATABASE IF NOT EXISTS auth_db'

echo "==> build + load auth image (auth-service:dev)"
docker build -t auth-service:dev -f services/auth/infra/docker/Dockerfile services/auth
kind load docker-image auth-service:dev --name "$CLUSTER"
echo "==> deploy auth (migrations run as initContainer)"
k apply -k services/auth/infra/k8s/overlays/kind
k -n "$NS" rollout status deploy/auth-service --timeout=180s

echo "==> Envoy Gateway (controller + Gateway API CRDs)"
# helm uses the CURRENT kubecontext, not kubectl's -- pin it too, or an active
# AWS/EKS context would get the controller + CRDs installed into it.
helm upgrade --install eg oci://docker.io/envoyproxy/gateway-helm \
  --version v1.2.0 --kube-context "$CTX" -n envoy-gateway-system --create-namespace
k -n envoy-gateway-system rollout status deploy/envoy-gateway --timeout=180s

echo "==> edge TLS (self-signed; CN must be the issuer host)"
if ! k -n "$NS" get secret edge-tls >/dev/null 2>&1; then
  tmp="$(mktemp -d)"
  openssl req -x509 -newkey rsa:2048 -nodes -days 365 \
    -subj "/CN=auth.airbnb.local" -addext "subjectAltName=DNS:auth.airbnb.local" \
    -keyout "$tmp/tls.key" -out "$tmp/tls.crt"
  k -n "$NS" create secret tls edge-tls --cert="$tmp/tls.crt" --key="$tmp/tls.key"
  rm -rf "$tmp"
else
  echo "    edge-tls already exists"
fi

echo "==> observability (Alloy, Tempo, Loki, Mimir, Grafana, Beyla)"
# After Envoy Gateway (its CRDs include ReferenceGrant), before the Gateway
# (Envoy sends its spans to Alloy). First run pulls about 2 GB of images.
k apply -k shared-infra/observability
for d in alloy tempo loki mimir grafana; do
  k -n observability rollout status "deploy/$d" --timeout=300s
done

echo "==> gateway + base routes"
# envoyproxy-kind.yaml pins the data-plane Service to NodePort 30080/30443 (kind
# has no LoadBalancer). The GatewayClass references it via parametersRef, so it
# MUST be applied or the Gateway provisions a LoadBalancer that stays pending.
k apply -f shared-infra/k8s/gateway/envoyproxy-kind.yaml \
  -f shared-infra/k8s/gateway/gatewayclass.yaml \
  -f shared-infra/k8s/gateway/gateway.yaml \
  -f shared-infra/k8s/gateway/httproute-auth.yaml \
  -f shared-infra/k8s/gateway/httproute-users.yaml \
  -f shared-infra/k8s/gateway/httproute-otlp.yaml
k -n "$NS" wait gateway/edge --for=condition=Programmed --timeout=120s

echo "==> SpiceDB (PDP) + schema/seed"
k apply -f shared-infra/k8s/authz/spicedb.yaml
k -n "$NS" rollout status deploy/spicedb --timeout=120s
k apply -f shared-infra/k8s/authz/schema-seed-job.yaml
k -n "$NS" wait --for=condition=complete job/spicedb-seed --timeout=120s

echo "==> build + load edge-authz image (edge-authz:dev)"
if [[ ! -f services/edge-authz/go.sum ]]; then
  echo "    go.sum missing -> running 'go mod tidy' (needs network)"
  (cd services/edge-authz && go mod tidy)
fi
docker build -t edge-authz:dev services/edge-authz
kind load docker-image edge-authz:dev --name "$CLUSTER"
echo "==> deploy edge-authz (PEP) + ext_authz policy"
k apply -f services/edge-authz/infra/k8s/deploy.yaml
k -n "$NS" rollout status deploy/edge-authz --timeout=120s
k apply -f shared-infra/k8s/gateway/security-policy.yaml

if [[ "$CLIENT_LOCAL" == "1" ]]; then
  echo "==> client tier SKIPPED (--client-local): run Redis + BFF + web on the host."
  echo "    BFF .env: BFF_ISSUER=https://auth.airbnb.local:8443, NODE_TLS_REJECT_UNAUTHORIZED=0,"
  echo "    BFF_REDIRECT_URI=http://localhost:3000/auth/callback (already registered)."
else
  echo "==> Redis (BFF session store)"
  k apply -f shared-infra/k8s/redis/redis.yaml
  k -n "$NS" rollout status deploy/redis --timeout=120s

  echo "==> build + load bff + web images"
  docker build -t bff:dev -f services/bff/infra/docker/Dockerfile services/bff
  kind load docker-image bff:dev --name "$CLUSTER"
  docker build -t web:dev -f apps/web/infra/docker/Dockerfile apps/web
  kind load docker-image web:dev --name "$CLUSTER"

  echo "==> deploy bff + web + their routes"
  k apply -f services/bff/infra/k8s/bff.yaml
  k apply -f apps/web/infra/k8s/web.yaml
  k apply -f shared-infra/k8s/gateway/httproute-bff.yaml \
    -f shared-infra/k8s/gateway/httproute-web.yaml

  # Resolve the external issuer host in-cluster to the Envoy data-plane Service,
  # so BFF discovery + id_token iss line up with what the browser hits.
  echo "==> point BFF at the gateway (hostAliases)"
  gwip="$(k get svc -n envoy-gateway-system \
    -l gateway.envoyproxy.io/owning-gateway-name=edge \
    -o jsonpath='{.items[0].spec.clusterIP}')"
  [[ -n "$gwip" ]] || { echo "could not find Envoy data-plane Service ClusterIP"; exit 1; }
  k -n "$NS" patch deploy bff --type merge \
    -p "{\"spec\":{\"template\":{\"spec\":{\"hostAliases\":[{\"ip\":\"$gwip\",\"hostnames\":[\"auth.airbnb.local\"]}]}}}}"
  k -n "$NS" rollout status deploy/bff --timeout=120s
  k -n "$NS" rollout status deploy/web --timeout=120s
fi

echo "==> verify auth health"
k -n "$NS" port-forward svc/auth-service 8000:8000 >/dev/null 2>&1 &
PF=$!; trap 'kill $PF 2>/dev/null || true' EXIT
sleep 3
curl -fsS http://localhost:8000/health/ready >/dev/null && echo "  <- auth /health/ready OK"

echo ""
echo "==> DONE. Add to your hosts file:  127.0.0.1 auth.airbnb.local"
echo "    Then open https://auth.airbnb.local:8443/ (accept the self-signed cert)."
echo "    Traces, logs, metrics: kubectl --context $CTX -n observability port-forward svc/grafana 3001:3000"
echo "    Then open http://localhost:3001/"
[[ "$CLIENT_LOCAL" == "1" ]] && echo "    (client tier is local — start Redis, BFF, and web yourself.)"
exit 0
