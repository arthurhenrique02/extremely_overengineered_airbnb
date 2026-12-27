# Plano v2 — Extremely Overengineered Airbnb

> **Objetivo**: clonar o Airbnb como desculpa para praticar, de forma deliberadamente
> over-engineered, os pilares de **sistemas distribuídos**: microserviços, IaC, gRPC,
> event-driven (Kafka), Event Sourcing + CQRS + Saga, segurança nível empresa
> (IAM/Zero-Trust), service mesh, observabilidade e persistência poliglota.
> **Aprendizado > entrega.** Dev solo, laptop, sem créditos AWS. Timeline ~1 ano.
>
> Esta v2 **revisa as decisões** do plano anterior (`PLANO.md` / `airbnb-overengineered-project.md`)
> considerando o estado da tecnologia em **dez/2026** e um conjunto de decisões confirmadas
> uma a uma. Foco desta versão: **o geral** (arquitetura, decisões, catálogo de serviços,
> roadmap macro). O passo-a-passo por serviço vem depois.

---

## Índice

1. [O que mudou vs o plano antigo](#1-o-que-mudou-vs-o-plano-antigo)
2. [Decisões consolidadas (tabela mestra)](#2-decisões-consolidadas-tabela-mestra)
3. [Arquitetura alvo](#3-arquitetura-alvo)
4. [Catálogo de serviços](#4-catálogo-de-serviços)
5. [Mapa de persistência](#5-mapa-de-persistência)
6. [Segurança & IAM](#6-segurança--iam)
7. [Comunicação: gRPC + Kafka](#7-comunicação-grpc--kafka)
8. [Dados: Event Sourcing, CQRS, Outbox, CDC, Saga](#8-dados-event-sourcing-cqrs-outbox-cdc-saga)
9. [IA: Recommendation + Concierge](#9-ia-recommendation--concierge)
10. [Infra, IaC & observabilidade](#10-infra-iac--observabilidade)
11. [Convenções de repositório](#11-convenções-de-repositório)
12. [Estratégia de testes](#12-estratégia-de-testes)
13. [Roadmap macro por fases](#13-roadmap-macro-por-fases)
14. [Riscos & lembretes](#14-riscos--lembretes)
15. [Estado atual do repositório](#15-estado-atual-do-repositório)

---

## 1. O que mudou vs o plano antigo

As decisões abaixo foram revisadas uma a uma. A coluna "motivo" é o que justifica cada troca.

| Dimensão | Plano antigo | **Decisão v2** | Motivo |
|---|---|---|---|
| Edge gateway | Kong / Traefik | **Envoy Gateway** (Gateway API do k8s) | Data-plane único Envoy (mesmo do mesh), perf top, aprende Gateway API (futuro do ingress k8s) |
| Service mesh | Linkerd → Istio sidecar | **Istio ambient** (adiado p/ fase 2) | Ambient GA (Istio 1.24, 2024): sem sidecar, ztunnel por nó → leve. mTLS só importa com ≥2 serviços |
| AuthZ / PDP | OpenFGA | **SpiceDB** | Zanzibar mais fiel ao paper (zookies/consistência) + perf + caveats (ABAC embutido) |
| Streaming | Kafka (Strimzi) / Redpanda | **Strimzi/Kafka** (KRaft, sem ZK) | Kafka real + Debezium bem testado p/ CDC/Outbox; aprende operar Kafka. Redpanda descartado |
| IaC | Terraform | **OpenTofu** | Terraform virou BUSL (2023); OpenTofu = fork OSS (Linux Foundation), drop-in `.tf`, state-encryption nativo |
| IdP | Keycloak (doc original) | **IdP próprio** (Python) | "Não terceirizar o que se quer aprender": OAuth2/OIDC/PKCE/JWKS/refresh-rotation no osso |
| Wide-column | Cassandra "talvez" | **Cassandra** (Messaging) | Padrão de fato, OSS Apache limpo, transferível; caso real = chat/feed time-series |
| Chatbot IA | LangChain genérico | **Concierge** (agente LLM, modelo via `LLMPort`) | modelo local/API trocável; tools = function-calling nativo sobre gRPC. MCP = nota opcional/stretch |
| Frontend/BFF | BFF em Go | **React+TS + BFF Node/Bun** | TS ponta-a-ponta; BFF é dono da sessão + **token-handler** (Envoy Gateway não faz phantom-token turnkey) |
| GitOps | ArgoCD (stretch) | **ArgoCD** (fase tardia) | Pull-based, UI p/ ver estado, padrão de mercado |
| Segredos | Sealed Secrets / Vault | **Vault** | Cofre completo: dynamic secrets, PKI, rotation — aprende a fundo |
| Observabilidade | OTel + Prom/Grafana/Loki/Tempo | **OTel + Grafana LGTM + Beyla (eBPF)** | Mimir no lugar de Prom puro; Beyla = tracing zero-code via eBPF; Alloy = coletor unificado |
| Object storage | MinIO | **SeaweedFS** (S3-compat) | MinIO esvaziou o console OSS (2025) → confiança da comunidade caiu. SeaweedFS mantido (Apache-2.0), ótimo p/ muitos arquivos pequenos (fotos). API S3 → código não muda |

**Mantido do plano antigo** (continua a melhor escolha): monorepo; microserviços + event-driven;
Go no core transacional + Python no auth/IA; gRPC sync + Kafka async; **CockroachDB** como OLTP
(agora em **todos** os serviços — ver §2); poliglota com moderação (Neo4j/OpenSearch/ClickHouse);
Stripe test-mode no pagamento; supply-chain Cosign/Trivy/Syft; CI GitHub Actions; kind local;
LocalStack+SeaweedFS como lane de estudo AWS.

> ⚠️ **Nota de licença/recurso** (consciente, não bloqueante): CockroachDB mudou p/ licença não-OSS
> em 2024 (grátis abaixo de $10M de receita → ok p/ estudo). Cockroach-em-tudo pesa mais RAM no
> laptop; mitiga-se rodando só o subconjunto em uso, poucas réplicas no kind.

---

## 2. Decisões consolidadas (tabela mestra)

| Dimensão | Decisão final | Observação |
|---|---|---|
| Estilo | Microserviços + Event-Driven | ES/CQRS/Saga só em domínio crítico |
| Repositório | **Monorepo** | CI path-based; protos/libs compartilhados |
| Arquitetura por serviço | **Hexagonal** (ports & adapters) | domain / application / adapters |
| Linguagens | **Go** (core transacional) + **Python** (auth, IA) + **Node/Bun** (BFF) | TS no front |
| Comunicação sync | **gRPC** | `.proto` em `shared-protos/`, gerado com **buf** |
| Comunicação async | **Kafka** (Strimzi, KRaft) | Schema Registry (Avro/Protobuf) |
| OLTP | **CockroachDB** (todos os serviços) | database-per-service (schema/instância lógica própria) |
| Especializados | **OpenSearch** (search+kNN), **Neo4j** (grafo), **ClickHouse** (OLAP), **Cassandra** (wide-column) | só com caso de uso real |
| Cache/sessão | **Redis** | cache, sessão BFF, rate-limit, locks |
| Object storage | **SeaweedFS** (S3-compat) | fotos; presigned URLs; eficiente p/ muitos arquivos pequenos |
| Edge gateway (north-south) | **Envoy Gateway** (Gateway API) | TLS, roteamento, rate-limit, ext_authz → SpiceDB |
| Service mesh (east-west) | **Istio ambient** (fase 2) | mTLS interno, ztunnel + waypoint onde precisar L7 |
| IdP (AuthN) | **`auth_service` próprio** | OAuth2/OIDC/PKCE/JWKS/refresh-rotation |
| PDP (AuthZ) | **SpiceDB** (ReBAC/Zanzibar) | tuplas sync via eventos; caveats p/ ABAC |
| Sessão web | **BFF (Node/Bun)** token-handler | cookie opaco HttpOnly; token nunca no browser |
| Pagamento | **Go + Event Sourcing** + **Stripe test-mode** | ledger append-only; webhook HMAC; idempotência |
| IaC | **OpenTofu** | aponta p/ kind + LocalStack (lane AWS) |
| Orquestração local | **kind** | poucas réplicas |
| Observabilidade | **OpenTelemetry → Grafana LGTM (Loki/Grafana/Tempo/Mimir) + Beyla** | trace_id em tudo |
| GitOps | **ArgoCD** (fase tardia) | + Argo Rollouts p/ canary (stretch) |
| Segredos | **Vault** | dynamic secrets, PKI, rotation |
| Supply-chain | **Cosign + Trivy + Syft/Grype + Checkov** | SBOM, scan, assinatura de imagem |
| CI/CD | **GitHub Actions** | triggers path-based no monorepo |

---

## 3. Arquitetura alvo

Todo request externo entra pela **borda (Envoy Gateway)**; internamente os serviços conversam por
**gRPC** (sync) e **Kafka** (async); o tráfego interno é criptografado por **mTLS via Istio ambient**;
a autorização fina é decidida pelo **SpiceDB (PDP)**; cada serviço tem **seu próprio banco**.

```
                         Browser / Mobile (React + TS)
                                │  (só cookie opaco HttpOnly — nunca vê o token)
                                ▼
                     ┌────────────────────────┐
                     │  BFF (Node/Bun)         │  dono da sessão + token-handler
                     │  • OAuth2 code+PKCE      │  • guarda access/refresh server-side (Redis)
                     │  • CSRF, response-shaping│  • injeta Bearer real nas chamadas internas
                     └───────────┬─────────────┘
                                 ▼
                     ┌────────────────────────┐
                     │   Envoy Gateway         │  north-south (Gateway API)
                     │  • TLS term, roteamento │  • rate-limit · ext_authz → SpiceDB (PEP coarse)
                     └───────────┬─────────────┘
                                 │ gRPC/HTTP  (dentro do mesh Istio ambient → mTLS, ztunnel)
   ┌──────────┬──────────┬───────┼────────┬───────────┬───────────┬──────────┐
   ▼          ▼          ▼       ▼        ▼           ▼           ▼          ▼
┌──────┐ ┌────────┐ ┌────────┐ ┌──────┐ ┌────────┐ ┌─────────┐ ┌────────┐ ┌──────────┐
│ Auth │ │Listing │ │Search  │ │Book- │ │Payment │ │Verific. │ │Messag. │ │Recommend │
│(IdP) │ │ +Media │ │(CQRS)  │ │ing   │ │(ES)    │ │/KYC     │ │        │ │+Concierge│
│ Py   │ │  Go    │ │  Go    │ │ Go   │ │  Go    │ │  Py     │ │  Go    │ │   Py     │
└──┬───┘ └───┬────┘ └───┬────┘ └──┬───┘ └───┬────┘ └───┬─────┘ └───┬────┘ └────┬─────┘
   │ JWKS    │ outbox   │ index   │ Saga    │ ledger   │ PII cripto│ chat      │ grafo/RAG
   ▼         ▼          ▼         ▼         ▼          ▼           ▼           ▼
Cockroach Cockroach OpenSearch Cockroach Cockroach   Cockroach  Cassandra   Neo4j
        +SeaweedFS (+kNN p/RAG)         +EventStore +SeaweedFS            (+OpenSearch kNN)
   │         │          ▲         │         │          │           │
   └─────────┴──────────┼─────────┴─────────┴──────────┴───────────┘
                        ▼
              ┌──────────────────────┐        ┌──────────────────────┐
              │  Kafka (Strimzi)     │◀──────▶│  SpiceDB (PDP/ReBAC) │  ← tuplas sync via eventos
              └──────────┬───────────┘        └──────────────────────┘
                         │  (Debezium CDC lê o outbox e publica)
                         ▼
              ClickHouse (Analytics/clickstream)  ·  Notification (fan-out)
   ─────────────────────────────────────────────────────────────────────────
   Transversal:  OpenTelemetry + Beyla → Loki (logs) · Tempo (traces) · Mimir (metrics) · Grafana
   Segredos: Vault · Supply-chain: Cosign + Trivy · Lane AWS de estudo: LocalStack + SeaweedFS (OpenTofu)
```

> **Regra de ouro**: nenhum serviço acessa o banco de outro. Só gRPC ou eventos.

---

## 4. Catálogo de serviços

MVP funcional = **Auth + Listing + Media + Search + Availability + Booking + Payment** (+ BFF).
O resto é expansão incremental. Cada serviço segue o padrão hexagonal.

### Core (MVP)

| # | Serviço | Lang | Comunicação | Banco | Padrões-chave |
|---|---------|------|-------------|-------|---------------|
| 1 | **Auth (IdP)** | Py | gRPC `ValidateToken` | Cockroach | OAuth2/OIDC/PKCE, JWKS + rotação, refresh rotation + reuse-detection |
| 2 | **User/Profile** | Go | gRPC + eventos | Cockroach | dono do estado de trust (`is_verified`, `can_host`) |
| 3 | **Listing** | Go | gRPC + Outbox | Cockroach | outbox, fotos via Media |
| 4 | **Media** | Go | gRPC/REST | SeaweedFS | presigned URLs, variantes de imagem |
| 5 | **Search** | Go | eventos (CQRS) | OpenSearch | read-model puro, full-text + geo + kNN |
| 6 | **Availability/Pricing** | Go | eventos (CQRS) | Cockroach + Redis | calendário, read-heavy |
| 7 | **Booking** | Go | gRPC + Saga | Cockroach | Saga orquestrada, idempotência, anti-overbooking |
| 8 | **Payment** | Go | eventos + webhook | Cockroach + Event Store | **Event Sourcing** ledger, Stripe test-mode (HMAC) |

### Plataforma / borda

| # | Serviço | Lang | Banco | Padrões-chave |
|---|---------|------|-------|---------------|
| 9 | **BFF** (web) | Node/Bun | Redis (sessão) | token-handler, cookie opaco, CSRF, response-shaping |
| 10 | **edge-authz** (PEP) | Go | — (chama SpiceDB) | implementa Envoy `ext_authz` → SpiceDB `CheckPermission`; valida JWT via JWKS. Tradutor Envoy↔SpiceDB |
| 11 | **Notification** | Py | Redis + Kafka | fan-out (e-mail/push), idempotente, DLQ |
| 12 | **Analytics/Clickstream** | Go/Py (consumer) | ClickHouse | OLAP de eventos de uso |

### Trust & Safety (expansão)

| # | Serviço | Lang | Banco | Padrões-chave |
|---|---------|------|-------|---------------|
| 13 | **Verification/KYC** | Py | Cockroach + SeaweedFS | Saga, OCR/face-match, PII cripto, porta p/ vendor |
| 14 | **Fraud/Risk** *(stretch)* | Py | Cockroach (+ sinais ClickHouse) | scoring de signup/booking/payment |
| 15 | **Payout/Ledger** *(stretch)* | Go | Cockroach + Event Store | repasse ao host; pode nascer dentro do Payment |

### Engajamento (expansão)

| # | Serviço | Lang | Banco | Padrões-chave |
|---|---------|------|-------|---------------|
| 16 | **Review** | Py | Cockroach | moderação simples |
| 17 | **Messaging** | Go | **Cassandra** | chat host↔guest, WebSocket, time-series por conversa |
| 18 | **Wishlist/Favorites** | Go | Cockroach | serviço simples — bom primeiro Go end-to-end |

### IA

| # | Serviço | Lang | Banco | Padrões-chave |
|---|---------|------|-------|---------------|
| 19 | **Recommendation** | Py | Neo4j | grafo user↔listing↔booking; Cypher |
| 20 | **Concierge** | Py | — (chama serviços via gRPC; OpenSearch kNN p/ RAG) | agente LLM (modelo via `LLMPort`), function-calling nativo; MCP opcional |

---

## 5. Mapa de persistência

| Banco | Papel | Serviços | O que se aprende |
|-------|-------|----------|------------------|
| **CockroachDB** | OLTP transacional | Auth, User, Listing, Availability, Booking, Payment, Verification, Review, Wishlist | distributed-SQL, transações serializáveis, (futuro) multi-region |
| **Redis** | cache / sessão / rate-limit | BFF, Availability, Notification | estruturas, TTL, locks |
| **OpenSearch** | full-text + facetas + geo + **kNN** | Search (read-model CQRS); retrieval do Concierge | inverted index, relevância, vetor/kNN |
| **Neo4j** | grafo | Recommendation | graph modeling, Cypher, traversals |
| **ClickHouse** | OLAP colunar | Analytics/Clickstream, sinais de Fraud | OLAP vs OLTP, agregações em escala |
| **Cassandra** | wide-column | Messaging | modelagem query-first, denormalização, AP |
| **SeaweedFS (S3)** | object storage | Media, Verification | presigned URLs; eficiente p/ bilhões de arquivos pequenos |
| **Event Store** (tabela append-only no Cockroach) | source-of-truth de eventos | Payment (e Payout) | Event Sourcing, replay, snapshot |

> **Vetor/RAG**: o Concierge começa usando **kNN do OpenSearch** para retrieval semântico — evita um
> vector DB dedicado agora. Migrar p/ Qdrant depois é opcional, se quiser estudar vector DB dedicado.

---

## 6. Segurança & IAM

Duas metades, nunca colapsadas num ponto só (defense-in-depth / Zero Trust):

- **AuthN (quem és)** → **IdP = `auth_service`** (próprio). OAuth2 Authorization Code + PKCE, OIDC,
  JWT assimétrico (RS256/EdDSA) com **JWKS** exposto + rotação de `kid`, **refresh rotation + reuse
  detection**, MFA/TOTP (stretch). Hash de senha com Argon2.
- **AuthZ (o que podes)** → **PDP = SpiceDB** (ReBAC/Zanzibar). Guarda tuplas (`user:x owner listing:42`),
  responde `check(...)`. Tuplas sincronizadas por **eventos Kafka** (`listing.created` → grava tupla
  `owner`). **Caveats** (condições) cobrem ABAC (hora/país/`is_verified`) sem precisar de OPA.

### 6.1. Provisionamento de tuplas (quem escreve relações no SpiceDB)

> Decisão registada em [`docs/edge/adr/0003-event-driven-tuple-provisioning.md`](edge/adr/0003-event-driven-tuple-provisioning.md).

O SpiceDB não infere nada: uma permissão só existe se a **tupla** existir. Logo é preciso definir
**quem escreve a tupla e quando** — e a regra vale para toda permissão futura (criar casa p/ alugar,
reservar, ver a home, admin), não só "dono da própria conta".

**Regra (alvo):** nenhum serviço de domínio escreve no SpiceDB diretamente.

1. O serviço dono do recurso grava, **na mesma transação Cockroach**, a linha de domínio **+ um evento
   no outbox** (`auth_service` → `user.registered`; depois `listing.created`, `booking.confirmed`, …).
   Evita *dual-write* (§8 Outbox).
2. **Debezium (CDC)** lê o outbox e publica no **Kafka** (Strimzi/KRaft).
3. Um **consumer de sincronização de tuplas** (não o `auth_service`, não o PEP `edge-authz` — que
   permanece **read-only**) consome os eventos e escreve as relações via `WriteRelationships(TOUCH)` —
   **idempotente** (criar-ou-no-op; replay seguro). Um único escritor para **todas** as tuplas.
4. Entrega **at-least-once** → consumer **idempotente** (dedup por `event_id`/`aggregate_id` + `TOUCH`).

Para a conta própria: `user.registered` → `account:{user_id}#owner@user:{user_id}`. Como `view` e
`edit` resolvem por `owner`, essa única tupla já dá ao utilizador ver/editar o próprio perfil. Ver
**outros** perfis, admin, `follow` etc. são políticas ainda **não modeladas** — modeladas quando o
recurso/relacionamento existir (mesmo mecanismo event-driven).

**Falha na escrita (o utilizador *precisa* da permissão):** como o outbox torna o evento durável, ele
não se perde. Ordem de recuperação: **retry/backoff** → **DLQ com alerta** (não é cemitério: "conta
sem tupla de dono" é incidente, O11y) → **redrive automático** quando o SpiceDB recupera (seguro por
ser `TOUCH`) → **sweep de reconciliação** periódico (diff contas×tuplas, `TOUCH` o que faltar) como
backstop. Aceita-se uma **janela curta e monitorizada** de "conta existe, ainda não autorizada".
**`edge-authz` nunca ganha credencial de escrita**; só o consumer de sincronização escreve.

**Estado atual (Fase 1 — nada disto construído):** o `auth_service` continua **síncrono e sem
conhecer SpiceDB**. Esta secção **documenta o alvo**; a escrita event-driven é **trabalho futuro,
para quando o Kafka for implementado** (fase a definir, ver ticket `fase-1/15`). Utilizadores já
existentes são cobertos por um **backfill manual, uma única vez** (Job idempotente em
`shared-infra/k8s/authz/backfill-ownership-job.yaml`) — explicitamente **fora do workflow**, não uma
ferramenta operacional.

**A planear (quando o Kafka entrar):** nome/casa concretos do consumer de sincronização; o **tópico
de DLQ** e o **job de redrive**; a periodicidade do sweep de reconciliação; o modelo de permissões
cross-user/admin/`follow`.

Camadas (vários **PEP**, um **PDP**):

| Camada | Papel | Ferramenta | Termo |
|--------|-------|------------|-------|
| IdP | emite identidade/token | **auth_service** | — |
| Sessão web | token server-side, cookie opaco | **BFF (Node/Bun)** | token-handler |
| Borda | TLS, rate-limit, authz coarse | **Envoy Gateway** + **edge-authz** (ext_authz → SpiceDB) | PEP |
| Decisão de política | ReBAC/ABAC central | **SpiceDB** | PDP |
| Serviço | authz fina de domínio | cada microserviço (check no SpiceDB) | PEP |
| Mesh | mTLS serviço↔serviço | **Istio ambient** | — |

**Token nunca no browser**: BFF faz o OAuth2 code+PKCE, guarda access/refresh no Redis, entrega ao
browser só um cookie opaco `HttpOnly + Secure + SameSite`. Protege CSRF + valida `Origin/Referer`.

Escada avançada (aplicar por fase, com moderação): mTLS interno · rotação JWKS · assinatura HMAC de
webhook (Stripe) · Schema Registry · cripto/tokenização de PII (Verification) · Vault (envelope
encryption) · SBOM + assinatura de imagem (Cosign) · rate-limit distribuído (Envoy + Redis).

---

## 7. Comunicação: gRPC + Kafka

- **gRPC (sync)**: contratos `.proto` versionados em `shared-protos/` (single source of truth p/ Go,
  Python, Node). Codegen + lint + breaking-change via **buf**. Uso: validação de token server-to-server,
  leitura cross-service crítica (Booking → Availability/Listing). Deadlines, status codes, trace propagado.
- **Kafka (async)** via **Strimzi** (KRaft, sem Zookeeper): tópicos de fato no passado
  (`listing.created`, `booking.confirmed`, `payment.captured`, `identity.verified`). **Schema Registry**
  (Avro/Protobuf) com compat backward/forward. Entrega **at-least-once** → consumers **idempotentes**
  (chave `event_id`/`aggregate_id` + versão). Consumer groups, **DLQ**, retry/backoff, ordering por
  partição (particionar por `aggregate_id`). Não usar gRPC p/ propagar fato consumado — isso é evento.

---

## 8. Dados: Event Sourcing, CQRS, Outbox, CDC, Saga

- **Pub/Sub ≠ Event Sourcing**. Pub/Sub = comunicação (Kafka). ES = persistência (estado reconstruído
  por replay de eventos append-only, que são a source of truth).
- **Event Sourcing — com moderação**: ✅ Payment (ledger), Booking (ciclo de vida), Availability.
  ❌ Auth, CRUD simples, config, logs.
- **Transactional Outbox**: grava dado + linha de evento na **mesma transação** (Cockroach). Um relay
  publica no Kafka. Evita dual-write.
- **CDC com Debezium**: lê o outbox/changefeed e publica no Kafka automaticamente → eventual
  consistency resiliente. (Cockroach tem CHANGEFEED nativo — avaliar vs Debezium.)
- **CQRS**: Search e Availability como **read models** atualizados por eventos (write no Booking/Listing).
- **Saga (orquestrada) no Booking**: `hold availability → charge payment → confirm → notify`, com
  **passos compensáveis** (não há rollback distribuído, há compensação: refund, release hold).
- **Snapshotting** do agregado a cada N eventos; **idempotência** em endpoints de escrita críticos.

---

## 9. IA: Recommendation + Concierge

- **Recommendation** (Py, Neo4j): grafo user↔listing↔booking↔wishlist. Recomendações por traversal
  (co-visitação, "quem reservou X também reservou Y") e/ou embeddings. Consome eventos Kafka p/ manter o grafo.
- **Concierge** (Py): o **chatbot** da visão original. Um agente LLM que planeja viagem em linguagem
  natural e chama **tools** que mapeiam seus serviços — ex.: `search_listings`, `check_availability`,
  `create_booking_hold`, `get_recommendations`. **RAG** via **kNN do OpenSearch** (recupera
  listings/descrições por similaridade semântica). Guardrails: o Concierge só age via as mesmas APIs
  autenticadas (herda authz do SpiceDB) — nunca acessa banco direto.
  - **Modelo**: trocável via porta hexagonal **`LLMPort`** (adapter) — modelo local (Ollama: Llama/Qwen)
    ou API (DeepSeek/Claude). Domínio depende da interface, não do fornecedor → sem lock-in. Testes com `FakeLLMAdapter`.
  - **Tools**: default = **function-calling nativo** — tools = funções que chamam seu gRPC. Simples, 1 consumidor.
  - **Nota — MCP** *(opcional/stretch)*: expor as tools via Model Context Protocol **não é necessário**
    p/ um agente único chamando serviços próprios. Só compensa p/ estudar o padrão ou reusar as tools em
    outros clientes de IA (Claude Desktop/IDE). Fica como aprendizado posterior; é ortogonal ao modelo.

---

## 10. Infra, IaC & observabilidade

- **Containers**: Dockerfile multi-stage por serviço.
- **Kubernetes local**: **kind**, manifests seguindo `MICROSERVICE_TEMPLATE.md` (probes, security
  context, anti-affinity, topology spread). Poucas réplicas.
- **IaC**: **OpenTofu** em `shared-infra/tofu/` — módulos p/ namespaces, Strimzi (helm provider),
  CockroachDB (operator), Envoy Gateway, SpiceDB, Vault, observabilidade, e recursos LocalStack
  (lane AWS de estudo: S3/SQS/DynamoDB).
- **Observabilidade**: **OpenTelemetry SDK** em cada serviço + **Beyla** (eBPF, tracing zero-code) →
  **Alloy** (coletor) → **Loki** (logs) / **Tempo** (traces) / **Mimir** (metrics) → **Grafana**.
  `trace_id` propagado por gRPC/Kafka.
- **GitOps (fase tardia)**: **ArgoCD** + Argo Rollouts (canary) quando o CD estiver maduro.
- **Segredos**: **Vault** (dynamic secrets, PKI p/ mTLS, rotation). Nada hardcoded.
- **Supply-chain**: Syft (SBOM) + Grype/Trivy (scan) + Cosign (assinatura + verificação na admissão) +
  Checkov (IaC) + gitleaks (secret scanning).
- **CI**: **GitHub Actions** path-based: lint (ruff/golangci-lint/biome) → test → SAST → SBOM/scan →
  build → sign → push → (ArgoCD sincroniza).

---

## 11. Convenções de repositório

```
extremely_overengineered_airbnb/
├── PLANO-v2.md · MICROSERVICE_TEMPLATE.md
├── shared-protos/                 # contratos gRPC (.proto) + buf.yaml
├── shared-libs/                   # libs comuns (eventos, otel, errors) por linguagem
├── shared-infra/
│   ├── k8s/                       # namespaces, gateway, rbac (existe parcial)
│   ├── kafka/                     # Strimzi + tópicos + schema registry
│   ├── mesh/                      # Istio ambient
│   ├── authz/                     # SpiceDB (schema + tuplas seed)
│   ├── observability/             # otel/beyla/alloy + loki/tempo/mimir/grafana
│   ├── vault/                     # Vault
│   ├── localstack/                # lane AWS de estudo
│   └── tofu/                      # OpenTofu (modules/ + envs/local)
├── apps/web/                      # React + TS
├── services/
│   ├── auth/ (Py)  user/ (Go)  listing/ (Go)  media/ (Go)
│   ├── search/ (Go)  availability/ (Go)  booking/ (Go)  payment/ (Go)
│   ├── bff/ (Node/Bun)  edge-authz/ (Go)  notification/ (Py)  analytics/ (Go)
│   ├── verification/ (Py)  review/ (Py)  messaging/ (Go)  wishlist/ (Go)
│   └── recommendation/ (Py)  concierge/ (Py)
└── .github/workflows/             # CI path-based por serviço
```

- **Hexagonal por serviço**: `domain/` (models+ports) · `application/` (use cases, wiring/DI) ·
  `adapters/` (rest/grpc, persistence, kafka, llm, gateway).
- **Versionamento**: REST `/v1/...`; proto `package x.v1`; eventos `EventName.v1`.
- **Migrations**: Alembic (Py) / golang-migrate (Go).
- **ADRs**: registrar cada decisão de arquitetura em `docs/adr/`.

---

## 12. Estratégia de testes

> Política em uma linha: **pirâmide ancorada no hexágono** — test-first só no domínio/use-case
> (classicist, fake dos ports), test-after nos adapters, **spike-then-stabilize** no desconhecido,
> **Pact** nas fronteiras p/ não explodir E2E, **poucos** E2E + **chaos** nos fluxos críticos.

### 12.1. Princípios

- **Pirâmide, não casquinha de sorvete**: muito unit, alguma integração/contrato, pouco E2E.
- **Test-first onde a regra é conhecível** (domínio/use-case) → invariante vira spec executável.
  **Test-after onde se aprende a ferramenta** (adapters/infra).
- **Classicist**: assere **estado/resultado** com **fakes dos ports**; mock só na borda externa real
  (webhook, LLM). Evita teste frágil acoplado a "quem chamou quem".
- **Spike-then-stabilize**: tech nova (SpiceDB, Istio, gRPC, CDC) → spike descartável p/ aprender o
  shape → joga fora → reescreve com teste.
- **Contrato (Pact) é a cola** entre serviços → a maioria dos commits não sobe o sistema inteiro.
- **E2E é caro/lento/flaky** → poucos, só o caminho do dinheiro + principais falhas. Chaos p/ resiliência.
- **Cobertura é sinal, não meta** — cubra regra e caminho de erro; não getters/DTO/plumbing/proto gerado.
- **CI path-based**: cada serviço roda só os próprios testes + verificação de contrato.

### 12.2. Níveis (pirâmide no hexágono)

```
                 ┌──────────────────────────────────────────┐
   E2E / Chaos   │ jornadas cross-service (poucas)           │  sistema todo (kind)
                 ├──────────────────────────────────────────┤
   Contrato      │ Pact: serviço ↔ colaboradores             │  fronteiras (sem subir tudo)
                 ├──────────────────────────────────────────┤
   Componente    │ serviço inteiro via sua API, wiring real  │  1 serviço, deps em Testcontainers
                 ├──────────────────────────────────────────┤
   Integração    │ 1 adapter ↔ dependência real              │  repo↔Cockroach, publisher↔Kafka
                 ├──────────────────────────────────────────┤
   Unit (maioria)│ domain + application, FAKE dos ports      │  ms, classicist, test-first (TDD aqui)
                 └──────────────────────────────────────────┘
```

| Nível | Escopo | Como / ferramenta |
|---|---|---|
| Unit (maioria) | domain + application, sem I/O | fake dos ports; test-first; milissegundos |
| Integração | 1 adapter ↔ dependência real | Testcontainers (Cockroach/Kafka/Redis/OpenSearch/Cassandra/Neo4j/ClickHouse) |
| Componente | serviço inteiro via sua API, wiring real | sobe o serviço + deps em container; chama gRPC/REST |
| Contrato | provider ↔ consumer sem subir tudo | **Pact** + Pact Broker self-host |
| E2E | jornada cross-service | Playwright (UI) / chamadas na borda (API) |
| Chaos | resiliência sob falha | LitmusChaos / Chaos Mesh no kind |
| Carga | latência/throughput | k6 |
| Segurança (DAST) | app rodando | OWASP ZAP |

### 12.3. Ferramentas por runtime

| Runtime | Unit | Integração | Outros |
|---|---|---|---|
| **Go** (core) | `go test` table-driven + testify/require | testcontainers-go | `httptest`; mockgen só na borda; gremlins (mutation, stretch) |
| **Python** (auth, IA) | pytest + pytest-asyncio | testcontainers-python | `httpx.AsyncClient`; fakes via `Protocol`; mutmut (stretch) |
| **Node/Bun** (BFF) | bun test / vitest | — | MSW p/ mock de upstream |
| **Front** (React/TS) | Testing Library (componente) | — | Playwright (E2E) |
| **Transversal** | — | — | Pact (go/py/js) + Broker · k6 · Litmus · ZAP · gitleaks/Trivy no CI |

### 12.4. Estratégia por serviço (o que usar · o que NÃO faz sentido)

| Serviço | Foco de teste | O que usar | O que NÃO faz sentido |
|---|---|---|---|
| **Auth (IdP)** | unit forte: JWKS, refresh rotation + reuse-detection, PKCE | pytest test-first dessas regras; integração Cockroach; **ZAP** no fluxo OAuth; Pact **provider** (`ValidateToken`) | E2E de UI próprio (login via componente/BFF); carga (não é hot path) |
| **User/Profile** | unit médio (regras de trust); contrato | go test unit; integração Cockroach; Pact provider | ES, chaos, E2E próprio |
| **Listing** | integração: **Outbox→Kafka**; contrato | go test unit domínio; integração Cockroach + assert da linha outbox publicada; Pact provider | TDD-first nos adapters; carga |
| **Media** | integração: SeaweedFS, presigned URL | testcontainers SeaweedFS/S3-mock; unit de validação de arquivo/tipo | unit-first (é I/O); contrato (pouca lógica) |
| **Search** | integração: indexação/CQRS/kNN; consumer idempotente | testcontainers OpenSearch; teste de consumer; unit do query-builder | TDD-first (depende da engine); E2E próprio |
| **Availability** | **unit forte**: cálculo de calendário, read-model anti-overbooking | go test test-first; integração Redis+Cockroach; chaos no consumer | E2E isolado |
| **Booking** | **unit MUITO forte**: Saga, compensação, idempotência + **chaos** | go test test-first da máquina de estados; integração; **Litmus** (falha no meio da Saga); Pact **consumer** (Availability/Payment) | — (é o coração; quase tudo cabe) |
| **Payment** | **unit MUITO forte**: ledger ES (reducers/replay/snapshot), idempotência; webhook | go test test-first; **Stripe test-mode** (integração real); verificação **HMAC** | mockar o Stripe inteiro; E2E de UI |
| **BFF** | componente: token-handler, cookie, CSRF; E2E UI; contrato consumer | bun test unit; **MSW** p/ upstream; **Playwright**; Pact consumer | integração de DB (não é dono de dados); ES |
| **Notification** | integração: consumer, retry, **DLQ**, idempotência | testcontainers Kafka; fake de e-mail/push | unit-first (fan-out I/O); contrato |
| **Analytics** | integração: ingestão ClickHouse, agregação | testcontainers ClickHouse | TDD-first; contrato; E2E |
| **Verification/KYC** | unit da **Saga** + segurança PII; integração OCR/storage | unit da Saga; **fake do vendor** (porta); integração SeaweedFS; teste de cripto/masking PII | E2E real de OCR (lento/flaky → fake); carga |
| **Messaging** | integração: Cassandra, WebSocket | testcontainers Cassandra; teste de WebSocket; unit de modelagem de conversa | TDD-first; contrato gRPC (é WS/evento) |
| **Recommendation** | integração: Neo4j, grafo; unit de score | testcontainers Neo4j; unit de traversal/score | TDD-first pesado; contrato |
| **Concierge** | unit de orquestração com **FakeLLMAdapter**; eval de qualidade | unit determinístico do agente; **golden-set/eval**; integração das tools (gRPC) | TDD contra LLM real (não-determinístico → caro/flaky); carga |
| **Wishlist** | unit simples + integração | go test unit; integração Cockroach | chaos, E2E, contrato pesado |

### 12.5. Casos especiais

- **Concierge / LLM**: saída **não-determinística** → nunca asserir string exata. Unit da **orquestração**
  (escolha de tool, loop) com **`FakeLLMAdapter`** determinístico; qualidade de resposta via **eval/golden-set**
  (métrica, roda à parte do CI de PR). TDD contra LLM real = caro/flaky → evitar.
- **Payment / Event Sourcing**: teste é **replay-based** — dado um stream de eventos, o reducer reconstrói
  o estado esperado; cobre **snapshot** + **idempotência** por `payment_id`. Integração via **Stripe test-mode**
  (não mockar o PSP inteiro) + verificação **HMAC** do webhook.
- **Booking / Saga**: test-first na **máquina de estados + compensações**; **chaos** mata pod no meio
  (hold→charge→confirm) e verifica compensação/idempotência (sem overbooking, sem cobrança dupla).
- **Consumers Kafka** (Search, Notification, Recommendation, Analytics): testar **idempotência** (evento
  duplicado não duplica efeito) + **DLQ/retry** + ordering por partição.

### 12.6. O que NÃO fazer

- Não perseguir 100% de cobertura; não testar getters/DTO/plumbing/proto gerado.
- Não inverter a pirâmide (E2E demais).
- Não mockar o que é barato usar real (fake in-memory > mock; container > mock de DB).
- Não TDD contra API externa desconhecida (spike primeiro) nem contra LLM real.
- Não acoplar teste a detalhe de implementação (ordem de chamadas) — asserir comportamento.
- Não rodar E2E/chaos por commit — agendado/pré-release.

---

## 13. Roadmap macro por fases

Cada fase entrega algo rodável de ponta a ponta e ensina um pilar. Não pular fase. (Passo-a-passo
detalhado por serviço será elaborado à parte.)

**Planos detalhados:** Fase 0 → [`auth_service/fase-0-plan.md`](auth_service/fase-0-plan.md) ·
Fase 1 → [`fase-1-plan.md`](fase-1-plan.md).

| Fase | Entrega | Pilar aprendido |
|------|---------|-----------------|
| **0** | Fechar `auth_service`: IdP real (OAuth2/OIDC/JWKS/refresh) rodando local (docker-compose + Cockroach), rotas + use case + DI + Alembic + testes | AuthN, hexagonal, OAuth2 |
| **1** | `apps/web` (thin) · BFF (token-handler, cookie opaco) · Envoy Gateway na borda · SpiceDB + modelo inicial + **edge-authz** (ext_authz→SpiceDB) · O11y (OTel+Beyla+LGTM) · CI (GH Actions + Trivy/Cosign) | Sessão segura, PDP/ReBAC, observabilidade, CI |
| **2** | `listing` + `media` · `shared-protos` + buf · gRPC Listing↔Auth · **Istio ambient** (mTLS interno) | gRPC, contratos, service mesh |
| **3** | **Kafka (Strimzi)** + Outbox no Listing + Debezium CDC · `search` (OpenSearch, CQRS) · tuplas SpiceDB por evento | Event-driven, Outbox/CDC, CQRS |
| **4** | `availability` · `booking` (Saga) · `payment` (Event Sourcing + Stripe test-mode, webhook HMAC) | Saga, idempotência, Event Sourcing, pagamento |
| **5** | `verification/KYC` (PII cripto, Saga) · `review` · `messaging` (Cassandra, WebSocket) · `notification` · `wishlist` | PII/compliance, wide-column, chat, fan-out |
| **6** | `recommendation` (Neo4j) · **`concierge`** (LLM local/API via `LLMPort`, tools gRPC) · `analytics` (ClickHouse) | grafo, agente LLM/RAG, OLAP |
| **7** | Hardening: Vault · OpenTofu + LocalStack · ArgoCD + Rollouts (canary) · Cosign/SBOM · chaos (Litmus) · (stretch) Cockroach multi-region | GitOps, IaC, resiliência, supply-chain |

---

## 14. Riscos & lembretes

- **Escopo é infinito** — cada fase roda ponta a ponta antes de avançar. MVP = Core (§4).
- **Complexidade acidental** — ES/Saga só em Booking/Payment/Availability; não espalhar.
- **Custo local** — Cockroach-em-tudo + Kafka + N serviços + O11y + mesh pesa. Rodar só o subconjunto
  em uso; poucas réplicas no kind; subir dependências sob demanda.
- **Não terceirizar o que se quer aprender** (auth próprio) — mas terceirizar o que não é foco
  (Stripe test-mode em vez de reimplementar PSP).
- **Contratos primeiro** — versionar `.proto` e schemas de evento desde já.
- **Segredos** — nada hardcoded; Vault.
- **Duas lanes de infra** — OSS self-hosted (primária) vs AWS emulada (estudo). Não misturar sem intenção.

---

## 15. Estado atual do repositório

| Área | Situação |
|------|----------|
| `services/auth` | Movido de `auth_service/` → `services/auth/` (project root próprio; imports `src.…`) na Slice 0 da Fase 1. **Slice A completa**: `register/login/refresh/me`, JWT assimétrico + JWKS, DI/composition root, migrations Alembic, docker-compose (Cockroach), testes unit (29 ✓) + integração/componente (Testcontainers). **Pendente**: Slice B (auditado como não implementado) — plano em [`auth_service/slice-b-plan.md`](auth_service/slice-b-plan.md): B1 (code+PKCE, `/token`, OIDC discovery + `id_token`, login hospedado no auth) desbloqueia o BFF; B2 (rotação de `kid`, reset de senha, verificação de e-mail, MFA). |
| `shared-infra/k8s` | Namespaces, Kong (values + RBAC), RBAC de microserviços. **Nota**: Kong será substituído por Envoy Gateway (§1) — manifests Kong removidos na Slice 0 da Fase 1; RBAC reaproveitável. Reconciliar mismatch de ServiceAccount (`auth-service-sa` vs `auth-service`). |
| `MICROSERVICE_TEMPLATE.md` | Template k8s production-ready (deploy, service, ingress, probes, security context, anti-affinity). |
| Planejamento | Fase 0 planejada ([`auth_service/fase-0-plan.md`](auth_service/fase-0-plan.md)) + 7 ADRs. **Fase 1 planejada** ([`fase-1-plan.md`](fase-1-plan.md)): slices `0→A→B→C`, novos `services/bff` (Bun+Hono), `services/edge-authz` (Go), `apps/web` (React+TS thin); ADRs [bff/0001](bff/adr/0001-bun-hono.md), [edge-authz/0001](edge-authz/adr/0001-standalone-go-ext-authz-translator.md); [`GLOSSARY.md`](../GLOSSARY.md) (contexto Authorization). |

**Próximo passo imediato**: Fase 0 — completar `auth_service` como IdP real
(`register → login → me` rodando local + testado), incluindo Slice B (OAuth2 code+PKCE + OIDC
discovery), que é **pré-requisito** do BFF na Fase 1. Depois Fase 1 (ver plano detalhado).
