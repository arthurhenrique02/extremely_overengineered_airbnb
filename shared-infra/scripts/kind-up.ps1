# Fase 1 - bring up the FULL stack in local kind (opt A): Cockroach, auth,
# Envoy Gateway, SpiceDB, edge-authz, and the client tier (Redis + BFF + web),
# all behind one edge origin (https://auth.airbnb.local:8443). Idempotent.
#
# Decouple: pass -ClientLocal to skip Redis/BFF/web (and their routes) so you run
# them on the host for a fast loop; the in-cluster infra (gateway, SpiceDB,
# edge-authz, auth) still comes up. See docs/fase-1-kind-bringup.md.
#
# Prereqs: Docker Desktop, kind, kubectl, helm, openssl, go, bun, npm. Run from
# the repo root:  ./shared-infra/scripts/kind-up.ps1  [-ClientLocal]
param([switch]$ClientLocal)
$ErrorActionPreference = "Stop"

$Cluster = "airbnb"
$Ns = "microservices"
# kind names its kubeconfig context "kind-<cluster>". Pin EVERY kubectl call to
# it so the script can never touch another cluster (e.g. an AWS SSO EKS context
# that happens to be current) - those applies would fail with RBAC Forbidden and,
# worse, could target the wrong cluster. This makes the script context-agnostic.
$KubeCtx = "kind-$Cluster"
$Root = Resolve-Path (Join-Path $PSScriptRoot "..\..")
Set-Location $Root

# ".exe" is required: PowerShell names are case-insensitive and functions win over
# executables, so a bare "kubectl" here would call this function recursively.
function Kubectl { kubectl.exe --context $KubeCtx @args }

# openssl is often not on PATH on Windows; fall back to the one Git ships.
if (-not (Get-Command openssl -ErrorAction SilentlyContinue)) {
  $gitSsl = Join-Path $env:ProgramFiles "Git\usr\bin"
  if (-not (Test-Path (Join-Path $gitSsl "openssl.exe"))) { throw "openssl not found: install it or add it to PATH." }
  $env:Path += ";$gitSsl"
}

Write-Host "==> kind cluster '$Cluster'"
if ((kind get clusters) -notcontains $Cluster) {
  kind create cluster --name $Cluster --config shared-infra/k8s/kind/kind-config.yaml
} else {
  Write-Host "    already exists"
}

# Guard: the kind context must exist in kubeconfig before any kubectl runs.
if (-not (kubectl config get-contexts -o name 2>$null | Select-String -SimpleMatch $KubeCtx)) {
  throw "kube context '$KubeCtx' not found. Is the kind cluster '$Cluster' up and in your kubeconfig?"
}

Write-Host "==> namespace + shared RBAC"
Kubectl apply -f shared-infra/k8s/namespace.yaml
Kubectl apply -f shared-infra/k8s/microservices-rbac.yaml

Write-Host "==> CockroachDB (single-node, insecure)"
Kubectl apply -f shared-infra/k8s/cockroach/cockroach.yaml
Kubectl -n $Ns rollout status statefulset/cockroachdb --timeout=180s
Write-Host "==> create auth_db"
# Quote '--': PowerShell drops a bare -- when calling a function.
Kubectl -n $Ns exec cockroachdb-0 '--' cockroach sql --insecure -e 'CREATE DATABASE IF NOT EXISTS auth_db'

Write-Host "==> build + load auth image (auth-service:dev)"
docker build -t auth-service:dev -f services/auth/infra/docker/Dockerfile services/auth
kind load docker-image auth-service:dev --name $Cluster
Write-Host "==> deploy auth (migrations run as initContainer)"
Kubectl apply -k services/auth/infra/k8s/overlays/kind
Kubectl -n $Ns rollout status deploy/auth-service --timeout=180s

Write-Host "==> Envoy Gateway (controller + Gateway API CRDs)"
# helm uses the CURRENT kubecontext, not kubectl's -- pin it too, or an active
# AWS/EKS context would get the controller + CRDs installed into it.
helm upgrade --install eg oci://docker.io/envoyproxy/gateway-helm `
  --version v1.2.0 --kube-context $KubeCtx -n envoy-gateway-system --create-namespace
Kubectl -n envoy-gateway-system rollout status deploy/envoy-gateway --timeout=180s

Write-Host "==> edge TLS (self-signed; CN must be the issuer host)"
if (-not (Kubectl -n $Ns get secret edge-tls -o name --ignore-not-found)) {
  $tmp = New-TemporaryFile
  openssl req -x509 -newkey rsa:2048 -nodes -days 365 `
    -subj "/CN=auth.airbnb.local" -addext "subjectAltName=DNS:auth.airbnb.local" `
    -keyout "$tmp.key" -out "$tmp.crt"
  Kubectl -n $Ns create secret tls edge-tls --cert="$tmp.crt" --key="$tmp.key"
  Remove-Item "$tmp", "$tmp.key", "$tmp.crt" -ErrorAction SilentlyContinue
} else { Write-Host "    edge-tls already exists" }

Write-Host "==> observability (Alloy, Tempo, Loki, Mimir, Grafana, Beyla)"
# After Envoy Gateway (its CRDs include ReferenceGrant), before the Gateway
# (Envoy sends its spans to Alloy). First run pulls about 2 GB of images.
Kubectl apply -k shared-infra/observability
foreach ($d in "alloy", "tempo", "loki", "mimir", "grafana") {
  Kubectl -n observability rollout status "deploy/$d" --timeout=300s
}

Write-Host "==> gateway + base routes"
# envoyproxy-kind.yaml pins the data-plane Service to NodePort 30080/30443 (kind
# has no LoadBalancer). The GatewayClass references it via parametersRef, so it
# MUST be applied or the Gateway provisions a LoadBalancer that stays pending.
Kubectl apply -f shared-infra/k8s/gateway/envoyproxy-kind.yaml `
  -f shared-infra/k8s/gateway/gatewayclass.yaml `
  -f shared-infra/k8s/gateway/gateway.yaml `
  -f shared-infra/k8s/gateway/httproute-auth.yaml `
  -f shared-infra/k8s/gateway/httproute-users.yaml `
  -f shared-infra/k8s/gateway/httproute-otlp.yaml
Kubectl -n $Ns wait gateway/edge --for=condition=Programmed --timeout=120s

Write-Host "==> SpiceDB (PDP) + schema/seed"
Kubectl apply -f shared-infra/k8s/authz/spicedb.yaml
Kubectl -n $Ns rollout status deploy/spicedb --timeout=120s
Kubectl apply -f shared-infra/k8s/authz/schema-seed-job.yaml
Kubectl -n $Ns wait --for=condition=complete job/spicedb-seed --timeout=120s

Write-Host "==> build + load edge-authz image (edge-authz:dev)"
if (-not (Test-Path services/edge-authz/go.sum)) {
  Write-Host "    go.sum missing -> running 'go mod tidy' (needs network)"
  Push-Location services/edge-authz; go mod tidy; Pop-Location
}
docker build -t edge-authz:dev services/edge-authz
kind load docker-image edge-authz:dev --name $Cluster
Write-Host "==> deploy edge-authz (PEP) + ext_authz policy"
Kubectl apply -f services/edge-authz/infra/k8s/deploy.yaml
Kubectl -n $Ns rollout status deploy/edge-authz --timeout=120s
Kubectl apply -f shared-infra/k8s/gateway/security-policy.yaml

if ($ClientLocal) {
  Write-Host "==> client tier SKIPPED (-ClientLocal): run Redis + BFF + web on the host."
  Write-Host "    BFF .env: BFF_ISSUER=https://auth.airbnb.local:8443, NODE_TLS_REJECT_UNAUTHORIZED=0,"
  Write-Host "    BFF_REDIRECT_URI=http://localhost:3000/auth/callback (already registered)."
} else {
  Write-Host "==> Redis (BFF session store)"
  Kubectl apply -f shared-infra/k8s/redis/redis.yaml
  Kubectl -n $Ns rollout status deploy/redis --timeout=120s

  Write-Host "==> build + load bff + web images"
  docker build -t bff:dev -f services/bff/infra/docker/Dockerfile services/bff
  kind load docker-image bff:dev --name $Cluster
  docker build -t web:dev -f apps/web/infra/docker/Dockerfile apps/web
  kind load docker-image web:dev --name $Cluster

  Write-Host "==> deploy bff + web + their routes"
  Kubectl apply -f services/bff/infra/k8s/bff.yaml
  Kubectl apply -f apps/web/infra/k8s/web.yaml
  Kubectl apply -f shared-infra/k8s/gateway/httproute-bff.yaml `
    -f shared-infra/k8s/gateway/httproute-web.yaml

  # The BFF must resolve the external issuer host (auth.airbnb.local) in-cluster
  # to the Envoy data-plane Service, so discovery + id_token iss line up with the
  # browser. Resolve the gateway ClusterIP and patch hostAliases.
  Write-Host "==> point BFF at the gateway (hostAliases)"
  $sel = "gateway.envoyproxy.io/owning-gateway-name=edge"
  $jp = '{.items[0].spec.clusterIP}'
  $gwIP = Kubectl get svc -n envoy-gateway-system -l $sel -o "jsonpath=$jp"
  if (-not $gwIP) { throw "could not find the Envoy data-plane Service ClusterIP" }
  $patch = @{ spec = @{ template = @{ spec = @{ hostAliases = @(@{ ip = $gwIP; hostnames = @("auth.airbnb.local") }) } } } } | ConvertTo-Json -Depth 10 -Compress
  # Patch via file: Windows PowerShell 5.1 strips double quotes from native args.
  $patchFile = New-TemporaryFile
  [IO.File]::WriteAllText($patchFile.FullName, $patch)
  Kubectl -n $Ns patch deploy bff --type merge --patch-file $patchFile.FullName
  Remove-Item $patchFile -ErrorAction SilentlyContinue
  Kubectl -n $Ns rollout status deploy/bff --timeout=120s
  Kubectl -n $Ns rollout status deploy/web --timeout=120s
}

Write-Host "==> verify (through the edge)"
$pf = Start-Process kubectl -ArgumentList "--context $KubeCtx -n $Ns port-forward svc/auth-service 8000:8000" -PassThru -WindowStyle Hidden
try {
  Start-Sleep -Seconds 3
  Invoke-RestMethod http://localhost:8000/health/ready | Out-Null
  Write-Host "  <- auth /health/ready OK"
} finally { Stop-Process -Id $pf.Id -ErrorAction SilentlyContinue }

Write-Host ""
Write-Host "==> DONE. Add to your hosts file:  127.0.0.1 auth.airbnb.local"
Write-Host "    Then open https://auth.airbnb.local:8443/ (accept the self-signed cert)."
Write-Host "    Traces, logs, metrics: kubectl --context $KubeCtx -n observability port-forward svc/grafana 3001:3000"
Write-Host "    Then open http://localhost:3001/"
if ($ClientLocal) { Write-Host "    (client tier is local - start Redis, BFF, and web yourself.)" }
