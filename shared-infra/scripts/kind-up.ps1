# Fase 1 ticket 02: bring up the local kind cluster with Cockroach + the auth
# service deployed and healthy. Idempotent. Windows / PowerShell counterpart of
# kind-up.sh. Prereqs: Docker Desktop, kind, kubectl. Run from the repo root:
#   ./shared-infra/scripts/kind-up.ps1
$ErrorActionPreference = "Stop"

$Cluster = "airbnb"
$Ns = "microservices"
$Root = Resolve-Path (Join-Path $PSScriptRoot "..\..")
Set-Location $Root

Write-Host "==> kind cluster '$Cluster'"
if ((kind get clusters) -notcontains $Cluster) {
  kind create cluster --name $Cluster --config shared-infra/k8s/kind/kind-config.yaml
} else {
  Write-Host "    already exists"
}

Write-Host "==> namespace + shared RBAC"
kubectl apply -f shared-infra/k8s/namespace.yaml
kubectl apply -f shared-infra/k8s/microservices-rbac.yaml

Write-Host "==> CockroachDB (single-node, insecure)"
kubectl apply -f shared-infra/k8s/cockroach/cockroach.yaml
kubectl -n $Ns rollout status statefulset/cockroachdb --timeout=180s

Write-Host "==> create auth_db"
kubectl -n $Ns exec cockroachdb-0 -- cockroach sql --insecure -e 'CREATE DATABASE IF NOT EXISTS auth_db'

Write-Host "==> build + load auth image (auth-service:dev)"
docker build -t auth-service:dev -f services/auth/infra/docker/Dockerfile services/auth
kind load docker-image auth-service:dev --name $Cluster

Write-Host "==> deploy auth (migrations run as initContainer)"
kubectl apply -k services/auth/infra/k8s/overlays/kind
kubectl -n $Ns rollout status deploy/auth-service --timeout=180s

Write-Host "==> verify"
$pf = Start-Process kubectl -ArgumentList "-n $Ns port-forward svc/auth-service 8000:8000" -PassThru -WindowStyle Hidden
try {
  Start-Sleep -Seconds 3
  Invoke-RestMethod http://localhost:8000/health/ready | Out-Null
  Write-Host "  <- /health/ready OK"
  Invoke-RestMethod http://localhost:8000/.well-known/jwks.json | Out-Null
  Write-Host "  <- JWKS OK"
  Write-Host "==> auth is healthy in kind."
} finally {
  Stop-Process -Id $pf.Id -ErrorAction SilentlyContinue
}
