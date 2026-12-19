import argparse
import re
from pathlib import Path

from sqlalchemy import select, text

from app.db.postgres import Session
from app.models.sql import User


def main():
    path = Path(__file__).resolve().parents[1] / "sql" / "required_queries.sql"
    parts = re.split(r"^-- (SQL-\d+): (.+)\n", path.read_text(), flags=re.MULTILINE)
    queries = dict((key, (title, sql.strip())) for key, title, sql in
                   zip(parts[1::3], parts[2::3], parts[3::3], strict=True))
    parser = argparse.ArgumentParser(description="Run course SQL queries against PostgreSQL.")
    parser.add_argument("queries", nargs="*", metavar="SQL-N")
    parser.add_argument("--venue-id", type=int, default=1_000_001)
    parser.add_argument("--event-id", type=int, default=1_010_001)
    parser.add_argument("--user-id", type=int)
    parser.add_argument("--threshold-tickets", type=int, default=5)
    parser.add_argument("--customer-limit", type=int, default=10)
    args = parser.parse_args()
    requested = args.queries or queries.keys()
    unknown = set(requested) - queries.keys()
    if unknown:
        parser.error(f"Unknown queries: {', '.join(sorted(unknown))}")

    with Session() as session:
        if "SQL-2" in requested and args.user_id is None:
            args.user_id = session.scalar(select(User.id).where(User.email == "buyer1@example.test"))
            if args.user_id is None:
                parser.error("Run the seed script first or pass --user-id.")
        for key in requested:
            title, sql = queries[key]
            result = session.execute(text(sql), vars(args))
            print(f"\n{key} — {title}")
            print(" | ".join(result.keys()))
            for row in result:
                print(" | ".join(map(str, row)))


if __name__ == "__main__":
    main()
