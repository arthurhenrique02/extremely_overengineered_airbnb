# Shared Kubernetes Infrastructure

Shared Kubernetes configuration for the microservices architecture. The north-south edge is
**Envoy Gateway** (Kubernetes Gateway API), introduced in **Fase 1** — see
[`docs/fase-1-plan.md`](../../docs/fase-1-plan.md). Kong (the original edge) has been retired.

## Folder structure

```
shared-infra/k8s/
├── namespace.yaml              # microservices namespace
├── microservices-rbac.yaml     # shared Role + bindings (SAs are owned per service)
└── README.md                   # this file
```

Per PLANO §11, future edge/authz/observability manifests land under
`shared-infra/k8s/gateway/`, `shared-infra/k8s/authz/`, and `shared-infra/observability/`
as Fase 1 slices add them.

## Deployment order

1. **Namespace:**
   ```bash
   kubectl apply -f namespace.yaml
   ```

2. **Shared RBAC:**
   ```bash
   kubectl apply -f microservices-rbac.yaml
   ```

3. **Edge (Envoy Gateway):** installed in Fase 1 Slice A (`shared-infra/k8s/gateway/`).

4. **Individual services:** each service owns its manifests under `services/<name>/infra/k8s/`:
   ```bash
   kubectl apply -f ../../services/auth/infra/k8s/manifests/
   ```

## ServiceAccount ownership

Each service **owns** its ServiceAccount in its own manifests (e.g. `services/auth` defines
`auth-service-sa`). `microservices-rbac.yaml` only grants the shared read-only Role and binds
it to those ServiceAccounts — it does not create them, avoiding the earlier name mismatch.

## Adding a new microservice

1. Create `services/<name>/` mirroring `services/auth/`.
2. Add `infra/k8s/manifests/` (`deploy.yaml`, `service.yaml`, `configmap.yaml`,
   `secrets.yaml`, `serviceaccount.yaml`) and an `HTTPRoute` once Envoy Gateway is up.
3. Bind its ServiceAccount in `microservices-rbac.yaml` if it needs the shared Role.

## Security notes

- ServiceAccount tokens mounted only where needed.
- RBAC limited to the minimum (read-only configmaps/pods).
- Read-only root filesystem + security context enforced in containers.
- NetworkPolicies and mTLS (Istio ambient) arrive in Fase 2.
