# review-service

Requirement 1.7: lets a user who owns (or once owned) a game post a LIKE/DISLIKE
review, edit or delete it, react to other players' reviews, and report one for
Support to manually review — with removal if warranted. Reads (game reviews,
average rating) are open; writes require an access token.

## Architecture

Clean Architecture, organised by layer rather than by framework:

```
src/
  domain/          entities, value objects, domain events — no framework, no I/O
  application/      use cases, ports (repository/publisher/ownership-checker interfaces), DTOs
  infrastructure/    Postgres repository, Kafka producer/consumer, transactional outbox,
                     the HTTP client that asks catalog-service about ownership
  interfaces/        FastAPI routes, request/response schemas, JWT middleware
  core/              settings, the async DB session, the RFC 7807 error taxonomy, logging
```

Writes go through the transactional outbox: a use case saves domain state and an
outbox row in the same transaction, and a background dispatcher polls the outbox
and publishes to Kafka — so a review is never persisted without its event
eventually going out, and vice versa.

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
