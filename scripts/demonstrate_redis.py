import argparse
import json
from urllib.request import urlopen

from app.db.redis import TRENDING, detail_key, redis


def main():
    parser = argparse.ArgumentParser(description="Prove cold and warm event requests.")
    parser.add_argument("event_id", type=int, nargs="?", default=1_010_001)
    parser.add_argument("--url", default="http://localhost:8000")
    args = parser.parse_args()
    member = str(args.event_id)
    key = detail_key(args.event_id)
    redis.delete(key)
    before = redis.zscore(TRENDING, member) or 0
    for expected in ("MISS", "HIT"):
        with urlopen(f"{args.url}/events/{args.event_id}", timeout=10) as response:
            status = response.headers.get("X-Cache")
            payload = json.load(response)
        ttl = redis.ttl(key)
        assert status == expected, f"Expected {expected}, got {status}"
        assert ttl > 0 and payload["content"] and payload["venue"] and payload["ticket_types"]
        print(f"{status}: {payload['title']} | SQL venue and tickets + Mongo content | Redis TTL {ttl}s")
    after = redis.zscore(TRENDING, member)
    assert after == before + 2, f"Expected two views, got {after - before}"
    print(f"Redis sorted-set score: {before:g} -> {after:g}")


if __name__ == "__main__":
    main()
