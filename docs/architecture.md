# Architecture

```mermaid
flowchart TB
  Browser[Browser or Swagger] --> API[FastAPI routes and services]
  API -->|Catalog, checkout, order history, sales| PG[(PostgreSQL)]
  API -->|Event content and embedded reviews| MG[(MongoDB)]
  API -->|Cache-aside and view rankings| RD[(Redis)]
  Checkout[Checkout transaction] -->|Insert order, items and payment and update inventory| PG
  Checkout -->|Invalidate affected event detail after commit| RD
```

PostgreSQL enforces foreign keys and serializes purchases at the ticket-type row. MongoDB stores optional content fields around a unique numeric `eventId`. Redis stores JSON responses and view rankings.

Event detail first checks `event:detail:{id}`. A miss fetches a published event, venue and ticket types from PostgreSQL and reads flexible content from MongoDB. It writes combined JSON with a TTL of 60 seconds. Successful cold and warm requests increment the Redis sorted set `events:trending`. Each request has an `X-Cache` header. The benchmark bypass reads PostgreSQL and MongoDB and continues to count views, so both timing conditions include the same sorted-set write.

SQL event and inventory mutations invalidate the affected key after commit. A review or content mutation invalidates after a successful MongoDB write. Invalidation is best effort. A reader can repopulate stale data during a concurrent update, and failed Redis deletion can leave an older value until expiry. Checkout always rechecks inventory in PostgreSQL. Redis restarts can discard ranking counts. Content and SQL records are linked by application logic, so a failed MongoDB write during admin event creation is surfaced as a warning and can be retried through the content endpoint.

Users and events form a many-to-many relationship via users → orders → order items → ticket types → events. The price snapshot on each order item preserves the amount charged after admins edit ticket pricing. Payments reference orders and have unique transaction references. The seed and the purchase flow both maintain paid-order inventory.
