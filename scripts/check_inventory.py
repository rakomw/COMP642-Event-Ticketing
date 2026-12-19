from app.db.postgres import Session
from scripts.seed import check_inventory

if __name__ == "__main__":
    with Session() as session:
        check_inventory(session)
    print("Paid-order inventory check passed.")
