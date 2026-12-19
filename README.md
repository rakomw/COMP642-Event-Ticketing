# Event Ticketing Platform

Project for CSUN COMP 642. Full-stack event ticketing platform integrating PostgreSQL, MongoDB, and Redis as backend data stores, providing access via REST API or a demo frontend. Full report, presentation slides, and architecture diagrams are located under docs/.

## Start the local demo

Requires Docker Engine and the Docker Compose CLI plugin. On the first build, Docker downloads the base images and Python packages.


```sh
cp .env.example .env
docker compose up --build -d --wait
docker compose exec -T api python -m scripts.seed
curl -fsS http://127.0.0.1:8000/health
```

Open the [browser app](http://127.0.0.1:8000/) or [Swagger API](http://127.0.0.1:8000/docs). Set `API_PORT` in `.env` if port 8000 is occupied. Compose applies the Alembic migration when the API starts. The database services are reachable only inside the Compose network.

| Demo role | Email | Password |
|---|---|---|
| Buyer | `buyer1@example.test` | `Ticketing-demo-2026` |
| Administrator | `admin@example.test` | `Ticketing-demo-2026` |

Use Swagger's **Authorize** button with the access token returned by `POST /auth/login`. The browser app signs in directly. Prices are in USD and checkout only simulates payment. Reviews require a paid purchase for the event.

Search and category filters update as you type or select a category. Checkout shows a mock payment form and opens a receipt after confirmation. You can also reopen paid receipts from **Orders**. The receipt downloads a PDF ticket or emails it to the signed-in account's registered address.

In **Admin**, use **Create venue** to add a location and select it in the event editor. The API accepts `POST /admin/venues` with `name`, `address`, `city`, `state`, and `capacity`.

Use **Registration opens** and **Registration closes** when creating or editing an event. The API fields are `registration_starts_at` and `registration_ends_at` and accept ISO 8601 datetimes with offsets. Published events remain visible throughout. Checkout accepts purchases at the opening time and stops accepting them at the closing time. Registration must close at or before the event begins. API clients that omit both fields on creation get a window that opens immediately for future events and closes when the event starts. Existing events keep their original cutoff when the migration runs.

By default, Compose delivers ticket emails to the local [Mailpit inbox](http://127.0.0.1:8025/). To deliver to real inboxes, set `SMTP_HOST`, `SMTP_PORT`, `SMTP_SECURITY`, `SMTP_FROM`, and any required `SMTP_USERNAME` and `SMTP_PASSWORD` in `.env`, then recreate the API container with `docker compose up -d api`. Use `starttls` or `tls` as required by your relay. Set `MAILPIT_PORT` if port 8025 is occupied. [Mailpit Docker documentation](https://mailpit.axllent.org/docs/install/docker/)

Trending shows **Most Viewed** by Redis event detail views and **Most Booked** by the quantity of tickets on paid PostgreSQL orders. Each list is limited to ten published events.

## Run the demonstrations

```sh
docker compose exec -T api alembic check
docker compose exec -T api python -m scripts.check_inventory
docker compose exec -T api python -m scripts.demonstrate_sql
docker compose exec -T mongo mongosh --quiet --file /queries/required_queries.js
docker compose exec -T mongo mongosh --quiet --file /queries/demonstrate_crud.js
docker compose exec -T api python -m scripts.demonstrate_redis
docker compose logs --tail=20 api
curl -fsS http://127.0.0.1:8000/trending
curl -fsS http://127.0.0.1:8000/trending/bookings
```

To run individual queries, append their names to the SQL runner or set `MONGO_QUERY` on the Mongo command.

```sh
docker compose exec -T api python -m scripts.demonstrate_sql SQL-4 SQL-7 --threshold-tickets 8
docker compose exec -T -e MONGO_QUERY=M-5 mongo mongosh --quiet --file /queries/required_queries.js
```

The seed adds 12 published events, 24 ticket types, 8 accounts, and 20 historical orders over three calendar months. It can be rerun and preserves existing demo records, reviews, and view counts. Initial event dates are relative to the first seed. Use a fresh local Compose project to recreate the same demo with current future dates.

## Test and benchmark

```sh
docker compose exec -T -e RUN_INTEGRATION=1 api python -m pytest -q
docker compose exec -T api python -m scripts.benchmark_cache --runs 20 --output /tmp/cache-benchmark
mkdir -p results
docker compose cp api:/tmp/cache-benchmark/. ./results/
```

The integration suite adds and removes its own fixture data. Run it against a local demo stack. The benchmark uses a demo-only cache bypass and checks `X-Cache` for every measured request. Both conditions increment views. To use a host HTTP client, install `requirements-dev.txt` in a Python 3.12 virtual environment and run the benchmark directly with `--url http://127.0.0.1:8000`.

Stop containers with `docker compose down`. PostgreSQL and MongoDB volumes persist across normal stops. Redis holds disposable cache and popularity data.
