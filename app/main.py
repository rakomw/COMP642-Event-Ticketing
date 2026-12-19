import logging
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pymongo.errors import PyMongoError
from redis.exceptions import RedisError
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from starlette.concurrency import run_in_threadpool

from app.db.mongo import create_indexes, mongo
from app.db.postgres import engine
from app.db.redis import redis
from app.routers.admin import router as admin_router
from app.routers.events import router as events_router
from app.routers.orders import router as orders_router
from app.routers.users import router as users_router

logger = logging.getLogger("uvicorn.error")


@asynccontextmanager
async def lifespan(app):
    await run_in_threadpool(create_indexes)
    try:
        yield
    finally:
        engine.dispose()


app = FastAPI(title="Event Ticketing Platform", lifespan=lifespan)
app.include_router(events_router)
app.include_router(admin_router)
app.include_router(users_router)
app.include_router(orders_router)
frontend = Path(__file__).with_name("frontend")
app.mount("/assets", StaticFiles(directory=frontend), name="assets")


@app.get("/", include_in_schema=False)
def index():
    return FileResponse(frontend / "index.html")


def ping_postgres():
    with engine.connect() as connection:
        connection.execute(text("SELECT 1"))


@app.get("/health")
def health():
    stores = {}
    checks = {
        "postgres": (ping_postgres, SQLAlchemyError),
        "mongo": (lambda: mongo.admin.command("ping"), PyMongoError),
        "redis": (redis.ping, RedisError),
    }
    for name, (check, error_type) in checks.items():
        try:
            check()
            stores[name] = "ok"
        except error_type:
            stores[name] = "unavailable"
    healthy = all(status == "ok" for status in stores.values())
    return JSONResponse({"status": "ok" if healthy else "degraded", "stores": stores},
                        status_code=200 if healthy else 503)


@app.exception_handler(SQLAlchemyError)
@app.exception_handler(PyMongoError)
def database_unavailable(request, error):
    logger.error("Database error at %s", request.url.path, exc_info=error)
    return JSONResponse({"detail": "Database operation failed"}, status_code=503)
