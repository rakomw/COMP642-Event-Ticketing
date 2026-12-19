from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.core.config import POSTGRES_URL

engine = create_engine(
    POSTGRES_URL,
    pool_pre_ping=True,
    connect_args={"connect_timeout": 2, "options": "-c timezone=UTC"},
)
Session = sessionmaker(engine, expire_on_commit=False)


def get_session():
    with Session() as session:
        yield session
