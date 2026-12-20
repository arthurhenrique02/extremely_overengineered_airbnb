# authz — SpiceDB PDP (Fase 1 Slice B)

SpiceDB is the project's **PDP** (ReBAC / Zanzibar, PLANO §6). This directory is
the local-kind deployment + the initial `user`/`account` model. No enforcement
lives here — `services/edge-authz` is the PEP that calls this store, and Envoy's
`ext_authz` filter (ticket 08) is what actually gates a route.

| File | What |
|---|---|
| `schema.zed` | the source-of-truth ReBAC model (`user`, `account` with `view`/`edit`) |
| `spicedb.yaml` | SpiceDB Service + Deployment (in-memory, 1 replica) + preshared-key Secret |
| `schema-seed-job.yaml` | ConfigMap (mirrors `schema.zed`) + Job that writes the schema and seeds `account:demo-user-1#owner@user:demo-user-1` |

## Model

```zed
definition user {}

definition account {
  relation owner: user
  relation admin: user
  permission view = owner + admin
  permission edit = owner + admin
}
```

Self-ownership only. The account id equals the user id, so the protected route
`GET /v1/users/{id}` maps to `account:{id}#view@user:{caller}`. Domain resources
(`listing`, …) arrive in Fase 2 reusing this exact vocabulary.

## Apply (local kind)

```bash
kubectl apply -f shared-infra/k8s/authz/spicedb.yaml
kubectl -n microservices rollout status deploy/spicedb
kubectl apply -f shared-infra/k8s/authz/schema-seed-job.yaml
kubectl -n microservices wait --for=condition=complete job/spicedb-seed --timeout=60s
```

## Verify the model (ticket 06 acceptance)

`CheckPermission` directly against SpiceDB, with no enforcement in the path.
`zed` reads the context the seed Job created:

```bash
# allow — the owner can view their own account
zed permission check account:demo-user-1 view user:demo-user-1 --insecure
# => true

# deny — a different user cannot
zed permission check account:demo-user-1 view user:someone-else --insecure
# => false
```

> **Local-only.** In-memory datastore, 1 replica, a fixed preshared key
> (`spicedb-local-dev-key`) — a throwaway rotated via Vault in prod (Fase 7),
> where SpiceDB also gets a persistent datastore and multiple replicas.
