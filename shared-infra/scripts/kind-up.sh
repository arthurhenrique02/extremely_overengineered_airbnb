#!/usr/bin/env bash
# Fase 1 ticket 02: bring up the local kind cluster with Cockroach + the auth
# service deployed and healthy. Idempotent — safe to re-run.
#
# Prereqs on your machine: docker, kind, kubectl (>=1.27 for Gateway API later).
# Run from the repo root:  ./shared-infra/scripts/kind-up.sh
set -euo pipefail

CLUSTER="airbnb"
NS="microservices"
ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
cd "$ROOT"

echo "==> kind cluster '$CLUSTER'"
if ! kind get clusters | grep -qx "$CLUSTER"; then
  kind create cluster --name "$CLUSTER" --config shared-infra/k8s/kind/kind-config.yaml
else
  echo "    already exists"
fi

echo "==> namespace + shared RBAC"
kubectl apply -f shared-infra/k8s/namespace.yaml
kubectl apply -f shared-infra/k8s/microservices-rbac.yaml

echo "==> CockroachDB (single-node, insecure)"
kubectl apply -f shared-infra/k8s/cockroach/cockroach.yaml
kubectl -n "$NS" rollout status statefulset/cockroachdb --timeout=180s

echo "==> create auth_db"
kubectl -n "$NS" exec cockroachdb-0 -- \
  cockroach sql --insecure -e 'CREATE DATABASE IF NOT EXISTS auth_db'

echo "==> build + load auth image (auth-service:dev)"
docker build -t auth-service:dev -f services/auth/infra/docker/Dockerfile services/auth
kind load docker-image auth-service:dev --name "$CLUSTER"

echo "==> deploy auth (migrations run as initContainer)"
kubectl apply -k services/auth/infra/k8s/overlays/kind
kubectl -n "$NS" rollout status deploy/auth-service --timeout=180s

echo "==> verify"
kubectl -n "$NS" port-forward svc/auth-service 8000:8000 >/dev/null 2>&1 &
PF=$!
trap 'kill $PF 2>/dev/null || true' EXIT
sleep 3
curl -fsS http://localhost:8000/health/ready && echo "  <- /health/ready OK"
curl -fsS http://localhost:8000/.well-known/jwks.json >/dev/null && echo "  <- JWKS OK"
echo "==> auth is healthy in kind."
