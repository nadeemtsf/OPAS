import os
import logging
from dotenv import load_dotenv
from pymongo import MongoClient
from skyfield.api import load, EarthSatellite

load_dotenv()

log = logging.getLogger("opas")

MONGO_URI = os.getenv("MONGO_URI")
_client_options = {}
if MONGO_URI and "serverSelectionTimeoutMS" not in MONGO_URI:
    # Fail a request within seconds when the database is unreachable instead of
    # PyMongo's 30 s default, so the UI can report it promptly.
    _client_options["serverSelectionTimeoutMS"] = 8_000

# connect=False defers DNS/SRV resolution and server selection to the first
# query. A missing or unreachable cluster then fails individual requests
# (reported as HTTP 503) instead of crashing the process at import time.
client = MongoClient(MONGO_URI, connect=False, **_client_options)
from catalogues import ActiveCatalogue  # noqa: E402
collection = ActiveCatalogue(client["opas_db"])
ts = load.timescale()


def check_connection():
    """Log the active catalogue size; return it, or None when MongoDB is unavailable."""
    try:
        debris_count = collection.estimated_document_count()
        log.info("MongoDB connected — debris collection: ~%d documents", debris_count)
        return debris_count
    except Exception as e:
        log.warning("MongoDB connection check failed: %s", e)
        return None

_sat_cache = {}


def get_sat(doc):
    norad = doc.get("norad_id")
    tle1 = doc.get("tle_line1")
    tle2 = doc.get("tle_line2")
    if not tle1 or not tle2:
        return None
    cached = _sat_cache.get(norad)
    if cached and cached[0] == (tle1, tle2):
        return cached[1]
    try:
        sat = EarthSatellite(tle1, tle2, doc.get("name", ""), ts)
        _sat_cache[norad] = ((tle1, tle2), sat)
        return sat
    except Exception:
        return None


def make_skyfield_time(iso_str):
    from datetime import datetime, timezone
    dt = datetime.fromisoformat(iso_str.replace("Z", "+00:00"))
    return ts.from_datetime(dt.replace(tzinfo=timezone.utc) if dt.tzinfo is None else dt)
