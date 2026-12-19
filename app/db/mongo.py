from pymongo import MongoClient

from app.core.config import MONGO_DB, MONGO_URL

mongo = MongoClient(MONGO_URL, serverSelectionTimeoutMS=2000, tz_aware=True)
event_content = mongo[MONGO_DB]["event_content"]


def create_indexes():
    event_content.create_index("eventId", unique=True)
    for field in ("tags", "speakers.name", "genres", "reviews.rating"):
        event_content.create_index(field)
