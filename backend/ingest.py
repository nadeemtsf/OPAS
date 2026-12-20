import os
import math
import requests
from dotenv import load_dotenv
from skyfield.api import load, EarthSatellite
from pymongo import MongoClient

load_dotenv()

SPACE_TRACK_USER = os.getenv("SPACE_TRACK_USER")
SPACE_TRACK_PASS = os.getenv("SPACE_TRACK_PASS")
MONGO_URI = os.getenv("MONGO_URI")

LOGIN_URL = "https://www.space-track.org/ajaxauth/login"
QUERY_URL = (
    "https://www.space-track.org/basicspacedata/query"
    "/class/gp"
    "/DECAY_DATE/null-val"
    "/EPOCH/>now-30"
    "/orderby/NORAD_CAT_ID"
    "/format/json"
)


def authenticate():
    session = requests.Session()
    resp = session.post(LOGIN_URL, timeout=30, data={
        "identity": SPACE_TRACK_USER,
        "password": SPACE_TRACK_PASS,
    })
    resp.raise_for_status()
    return session


def fetch_tle_data(session):
    resp = session.get(QUERY_URL, timeout=120)
    resp.raise_for_status()
    return resp.json()


def compute_positions(satellites):
    ts = load.timescale()
    t = ts.now()
    documents = []

    for sat in satellites:
        try:
            name = sat["OBJECT_NAME"]
            norad_id = int(sat["NORAD_CAT_ID"])
            line1 = sat["TLE_LINE1"]
            line2 = sat["TLE_LINE2"]
            satellite = EarthSatellite(line1, line2, name, ts)
            subpoint = satellite.at(t).subpoint()

            lat = subpoint.latitude.degrees
            lon = subpoint.longitude.degrees
            alt = subpoint.elevation.km

            if not (math.isfinite(lat) and math.isfinite(lon) and math.isfinite(alt)):
                print(f"  SKIP {name} (NORAD {norad_id}): non-finite position")
                continue

            documents.append({
                "name": name,
                "norad_id": norad_id,
                "altitude_km": round(alt, 2),
                "tle_line1": line1,
                "tle_line2": line2,
                "location": {
                    "type": "Point",
                    "coordinates": [
                        round(lon, 4),
                        round(lat, 4),
                    ],
                },
            })
        except Exception as e:
            print(f"  SKIP record: {type(e).__name__}")

    return documents


def load_to_mongodb(documents, received=None):
    from catalogues import Catalogues
    with MongoClient(MONGO_URI, serverSelectionTimeoutMS=10000) as client:
        catalogues = Catalogues(client['opas_db'])
        previous = catalogues.current()
        received = len(documents) if received is None else received
        version = catalogues.stage(documents, received, received-len(documents), QUERY_URL)
        catalogues.activate(version, previous)
        print(f'Published catalogue version {version}')
    return len(documents)


def main():
    print("[1/5] Authenticating with Space-Track...")
    session = authenticate()
    print("  Done.")

    print("[2/5] Fetching the bounded Space-Track catalogue...")
    satellites = fetch_tle_data(session)
    print(f"  Received {len(satellites)} records.")

    print("[3/5] Computing orbital positions (skyfield)...")
    documents = compute_positions(satellites)
    print(f"  Computed {len(documents)} positions.")

    print("[4/5] Validating and publishing a versioned catalogue...")
    count = load_to_mongodb(documents, len(satellites))
    print(f"  Inserted {count} documents.")

    print("[5/5] 2dsphere index created on 'location'.")
    print("\nIngestion complete.")


if __name__ == "__main__":
    main()
