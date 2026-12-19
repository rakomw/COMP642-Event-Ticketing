# Redis keys

| Key | Type | Value | Expiration |
|---|---|---|---|
| `event:detail:{id}` | String | JSON combining PostgreSQL and MongoDB fields | 60 seconds by default |
| `events:trending` | Sorted set | Event ID as member, cumulative detail views as score | None |

The detail service uses `GET`, `SET EX`, and `DEL`. The popularity service uses `ZINCRBY` for valid views and `ZREVRANGE WITHSCORES` for ranking. It hydrates titles and publication status from PostgreSQL and returns the highest ten published events, scanning further when entries include unpublished events. A key expiry bounds most stale-window cases and lets repeated event views avoid work in both primary stores.
