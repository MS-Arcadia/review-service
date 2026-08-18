# review-service

Requirement 1.7: lets a user who owns (or once owned) a game post a LIKE/DISLIKE
review, edit or delete it, react to other players' reviews, and report one for
Support to manually review — with removal if warranted. Reads (game reviews,
average rating) are open; writes require an access token.

## Architecture

Clean Architecture, organised by layer rather than by framework:

```mermaid
graph TB
    intf["<b>interfaces/</b><br/>FastAPI routes, schemas,<br/>JWT + correlation middleware"]
    app["<b>application/</b><br/>use cases, ports, DTOs"]
    dom["<b>domain/</b><br/>Review, Rating, Report,<br/>domain events<br/><i>no framework, no I/O</i>"]
    infra["<b>infrastructure/</b><br/>Postgres repository, Kafka<br/>producer/consumer, outbox,<br/>catalog ownership client"]
    core["<b>core/</b><br/>settings, session, RFC 7807<br/>taxonomy, logging"]

    intf --> app --> dom
    infra --> app
    core -.-> intf & infra

    classDef i fill:#5b9bd5,stroke:#3d7ab5,color:#fff
    classDef a fill:#2d7dd2,stroke:#1a5a9e,color:#fff
    classDef d fill:#f5a623,stroke:#c4841c,color:#000
    classDef c fill:#7d5ba6,stroke:#5c4179,color:#fff
    class intf,infra i
    class app a
    class dom d
    class core c
```

Writes go through the transactional outbox: a use case saves domain state and an
outbox row in the same transaction, and a background dispatcher polls the outbox
and publishes to Kafka — so a review is never persisted without its event
eventually going out, and vice versa.

## Use cases

| # | Use case | Actor | Notes |
|---|---|---|---|
| 1 | Post a review | Owner of the game | Ownership is checked against Catalog's entitlement route |
| 2 | Edit own review | Author | |
| 3 | Delete own review | Author | |
| 4 | Read a game's reviews | Anyone | Public, paginated |
| 5 | Read a game's average rating | Anyone | Public |
| 6 | React to a review | Basic user | LIKE or DISLIKE, never on your own |
| 7 | Report a review | Basic user | Enters the moderation queue |
| 8 | Resolve a report | Support / Admin | Optionally deletes the review |

Requirement 1.7's subtlety, and the reason ownership is checked by *entitlement* rather
than *current ownership*: somebody who bought a game, played it and refunded it is still
entitled to an opinion about it. Catalog answers `ever_owned` separately from `active` for
exactly this.

## How it talks to the rest of the platform

```mermaid
graph LR
    gw["api-gateway"] -->|"REST /reviews/*"| r["review-service"]
    r -->|"REST: has this user<br/>ever owned this game?"| cat["catalog-service"]
    auth["auth-profile-service"] -->|"user-events"| r
    cat -->|"game-events"| r
    r -->|"review-events:<br/>ReviewPosted, ReviewDeleted,<br/>RatingChanged"| topic(("review-events"))
    topic --> notif["notification-service"]
    topic --> reco["recommendation-service"]

    classDef s fill:#2d7dd2,stroke:#1a5a9e,color:#fff
    classDef t fill:#f5a623,stroke:#c4841c,color:#000
    class gw,r,cat,auth,notif,reco s
    class topic t
```

| Direction | Peer | Why |
|---|---|---|
| Calls out (sync) | catalog-service | The entitlement check that gates posting a review |
| Consumes | `user-events` | Author display names |
| Consumes | `game-events` | Which games exist and are published |
| Publishes | `review-events` | Notification tells the developer; Recommendation treats a review as a taste signal |

## Infrastructure

| Concern | Choice |
|---|---|
| Language | Python 3.13, FastAPI |
| Storage | PostgreSQL — `arcadia_review`, SQLAlchemy 2 async + Alembic |
| Messaging | Kafka, transactional outbox with a `review-events.dlq` |
| Logging | JSON, correlation id per line |
| Metrics | `arcadia_http_*` |
| Port | 8088 |
| Deployment | 1 replica, HPA to 4 at 70% CPU |

## API

All routes are prefixed `/api/reviews`.

| Method | Path                                        | Auth        | Description                                  |
|--------|---------------------------------------------|-------------|-----------------------------------------------|
| POST   | `/`                                         | access token | Post a review (must own/have owned the game) |
| PUT    | `/{review_id}`                              | access token | Edit your own review                          |
| DELETE | `/{review_id}`                              | access token | Delete your own review                        |
| GET    | `/game/{game_id}`                           | none        | List a game's reviews                         |
| GET    | `/game/{game_id}/rating`                    | none        | A game's average rating                       |
| POST   | `/{review_id}/report`                       | access token | Report a review                               |
| POST   | `/{review_id}/react`                        | access token | LIKE or DISLIKE another user's review          |
| POST   | `/{review_id}/reports/{report_id}/resolve`  | SUPPORT/ADMIN | Resolve a report, optionally deleting the review |

Operational endpoints: `GET /livez`, `GET /readyz` (checks Postgres, 503 if
unreachable), `GET /metrics` (Prometheus).

Errors are RFC 7807 problem documents (`application/problem+json`):
`{type, title, status, detail, reason, details, trace_id}`.

## Events

Published to **`review-events`** (its own topic, plus a `review-events.dlq`
companion created at boot):

- `arcadia.review.v1.ReviewPosted`
- `arcadia.review.v1.ReviewEdited`
- `arcadia.review.v1.ReviewDeleted`
- `arcadia.review.v1.ReviewReported`
- `arcadia.review.v1.ReviewReacted`
- `arcadia.review.v1.ReviewReportResolved`

Every event uses the platform's shared envelope:

```json
{
  "event_id": "uuid4",
  "event_type": "arcadia.review.v1.ReviewPosted",
  "schema_version": 1,
  "occurred_at": "2026-07-30T12:00:00+00:00",
  "producer": "review-service",
  "aggregate_type": "review",
  "aggregate_id": "review-id",
  "payload": { "...": "..." }
}
```

Consumed (both shared topics; unrecognised event types are logged and ignored,
never dead-lettered — this is a convention for `-events` topics, unlike
`-commands` topics):

- `game-events` — awareness of which games exist/are published
- `user-events` — awareness of ban/unban state

Ownership itself (`may this user review this game`) is checked synchronously
against catalog-service's entitlement endpoint rather than derived from these
topics, because the answer must be current at the moment of posting.

## Configuration

| Variable | Default | Notes |
|---|---|---|
| `HTTP_PORT` | `8088` | |
| `DATABASE_URL` | *(required)* | `postgresql+asyncpg://...` |
| `RUN_MIGRATIONS` | `true` | `false` lets the process boot with no reachable database; `/readyz` reports the outage instead |
| `KAFKA_ENABLED` | `true` | set `false` to run with no broker |
| `KAFKA_BOOTSTRAP_SERVERS` | `localhost:9092` | |
| `KAFKA_ENSURE_TOPICS` | `true` | creates `review-events` + `.dlq` at boot |
| `TOPIC_USER_EVENTS` / `TOPIC_GAME_EVENTS` / `TOPIC_REVIEW_EVENTS` | `user-events` / `game-events` / `review-events` | |
| `JWT_SECRET` | *(required, ≥32 chars)* | shared platform secret |
| `JWT_ALGORITHM` | `HS256` | |
| `JWT_ISSUER` | `arcadia-auth` | |
| `JWT_AUDIENCE` | `arcadia` | |
| `CATALOG_SERVICE_URL` | `http://catalog-service:8082` | entitlement checks |
| `OUTBOX_POLL_INTERVAL_SECONDS` | `5` | |
| `OUTBOX_BATCH_SIZE` | `100` | |

See `.env.example` for the full list.

## Testing

```
make install
make test
```

Tests run against an in-memory `sqlite+aiosqlite` database through the same
async SQLAlchemy session/engine code path as production Postgres — no
external Postgres or Kafka is required.

## Running locally

Runs against the platform's shared `infra` stack (Postgres + Kafka), not its
own — this service does not ship its own `docker-compose.yml`.

```
make run    # uvicorn on port 8088
```
