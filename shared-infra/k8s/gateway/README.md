# Edge — Envoy Gateway (Gateway API)

Fase 1 ticket 03. The north-south edge (PLANO §1/§3/§6): TLS termination +
routing `/v1`, `/oauth2`, `/.well-known`, `/login-ui`, `/health` to the auth
service. Replaces Kong (retired in ticket 01). Deploy-verified on your kind
cluster — not runnable in the sandbox (no docker/kind).

## Install Envoy Gateway + apply

```bash
# 1) Gateway API CRDs + Envoy Gateway controller
helm install eg oci://docker.io/envoyproxy/gateway-helm \
  --version v1.2.0 -n envoy-gateway-system --create-namespace
kubectl wait --timeout=120s -n envoy-gateway-system \
  deploy/envoy-gateway --for=condition=Available

# 2) self-signed TLS for the HTTPS listener (local only)
openssl req -x509 -newkey rsa:2048 -nodes -days 365 \
  -subj "/CN=auth.airbnb.local" -keyout tls.key -out tls.crt
kubectl create secret tls edge-tls -n microservices \
  --cert=tls.crt --key=tls.key

# 3) class + gateway + routes
kubectl apply -f gatewayclass.yaml -f gateway.yaml \
  -f httproute-auth.yaml -f httproute-users.yaml
kubectl wait --timeout=120s -n microservices gateway/edge \
  --for=condition=Programmed
```

## ext_authz enforcement (ticket 08)

`security-policy.yaml` attaches an Envoy `ext_authz` check to the
`/v1/users` route only; the public paths stay unauthenticated. Apply **after**
SpiceDB (`../authz/`) and edge-authz (`../../../services/edge-authz/infra/k8s/`)
are up:

```bash
kubectl apply -f ../../../services/edge-authz/infra/k8s/deploy.yaml
kubectl -n microservices rollout status deploy/edge-authz
kubectl apply -f security-policy.yaml
```

## Verify

Through the gateway (NodePort mapped to host 8080/8443 in `../kind/kind-config.yaml`):

```bash
curl -k https://localhost:8443/.well-known/openid-configuration   # auth discovery (public)
curl -k https://localhost:8443/health/ready                       # public

# Protected route — needs a valid access token for the matching user.
# Own account -> 200; another user's account -> 403 at the edge (auth never hit).
curl -k -H "Authorization: Bearer $TOKEN" https://localhost:8443/v1/users/$MY_ID   # 200
curl -k -H "Authorization: Bearer $TOKEN" https://localhost:8443/v1/users/someone  # 403
```

The public paths must hit auth; the protected route must return `403` for a
non-owner **before** reaching auth. Kong objects must be absent.
