# Course requirements and verification

| Requirement | Implementation | Verification and evidence |
|---|---|---|
| User registration and sign-in | `POST /users`, `POST /auth/login`, browser account forms | Access tests and [browser run](evidence/browser-smoke.txt) |
| Browse events and view details | `GET /events`, `GET /events/{id}` | Cache and catalog test, [catalog](evidence/catalog.png), [event detail](evidence/event-detail.png) |
| Buy tickets and review past orders | Checkout service, `POST /orders`, `GET /users/me/orders` | Checkout success and history test, [browser run](evidence/browser-smoke.txt) |
| Review events | MongoDB embedded reviews, paid-purchase check | Review, authorization and invalidation tests, [browser run](evidence/browser-smoke.txt) |
| Top ten trending events | Redis sorted set and publication-filtered API | Cache test and [ten ranked results](evidence/trending.json) |
| Admin event and ticket type management | Admin event, ticket, and inventory routes | API access tests and [browser run](evidence/browser-smoke.txt) |
| Admin sales and activity analysis | Paid-order aggregates, embedded review counts, sorted-set view rankings | Checkout/API test and [admin dashboard](evidence/admin.png) |
| Seven relational entities and constraints | [SQLAlchemy models](../app/models/sql.py), Alembic migration, [ER diagram](er_diagram.mmd) | [Migration, seed and paid-order inventory check](evidence/schema-and-seed.txt) |
| One-to-many and many-to-many | SQL foreign keys and user-to-event join through order items | [ER diagram](er_diagram.mmd), SQL-2 output |
| Eight SQL queries, two 3+ table joins | [SQL-1 through SQL-8](../sql/required_queries.sql) | [Query output](evidence/sql-queries.txt), queries 2, 5, 6, 7 and 8 span at least three tables |
| Meaningful ACID transaction | [Checkout](../app/services/checkout.py) | Paid items, inventory, declined-payment rollback and concurrent oversell checks in [test results](evidence/test-results.txt) |
| Flexible MongoDB documents and indexes | [Model and examples](mongodb_model.md), index setup | [Eight query results](evidence/mongo-queries.txt), [CRUD and indexes](evidence/mongo-crud.txt) |
| MongoDB operators, projection and CRUD | [Mongo queries](../mongo/required_queries.js), [temporary-document demo](../mongo/demonstrate_crud.js) | [Query output](evidence/mongo-queries.txt) and [CRUD output](evidence/mongo-crud.txt) |
| Redis cache TTL, hit, miss and sorted set | [Cache and popularity service](../app/services/events.py), [key design](redis_key_design.md) | [Cold/warm proof and service trace](evidence/redis-demo.txt) |
| One operation across all three stores | Cold composite event detail | [Redis demo](evidence/redis-demo.txt) with all three stores, integration test for warm bypass |
| Architecture, ER, sample documents and key design | [Architecture](architecture.md), [ER](er_diagram.mmd), [MongoDB model](mongodb_model.md), [Redis keys](redis_key_design.md) | Design diagrams and data model in report |
| Controlled cache experiment and visualization | [Benchmark script](../scripts/benchmark_cache.py) | [Raw rows](../results/cache_benchmark.csv), [summary](../results/cache_benchmark_summary.json), and [plot](../results/cache_benchmark.png) |
| Final report and six architecture analysis questions | Report and supporting design notes | [Report PDF](course_project_report.pdf) |
| 20-minute presentation and Q&A | [Slides](course_project_presentation.pptx) and [demo script](demo_script.md) | Slides prepared, live rehearsal pending |
