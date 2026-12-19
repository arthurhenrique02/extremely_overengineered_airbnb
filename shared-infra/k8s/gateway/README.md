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

# 3) class + gateway + route
kubectl apply -f gatewayclass.yaml -f gateway.yaml -f httproute-auth.yaml
kubectl wait --timeout=120s -n microservices gateway/edge \
  --for=condition=Programmed
```

## Verify

Through the gateway (NodePort mapped to host 8080/8443 in `../kind/kind-config.yaml`):

```bash
curl -k https://localhost:8443/.well-known/openid-configuration   # auth discovery
curl -k https://localhost:8443/health/ready
```

Both should hit the auth service. Kong objects must be absent.
