"""Download monthly temperature and humidity per county from NASA POWER."""
import json
import subprocess
import time
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
RAW = ROOT / "data" / "raw"
CACHE = RAW / "nasa_power_cache"
CACHE.mkdir(parents=True, exist_ok=True)

features = json.loads((RAW / "geoBoundaries-KEN-ADM1.geojson").read_text(encoding="utf-8"))["features"]
rows = []
for i, f in enumerate(features, 1):
    county = f["properties"]["shapeName"]
    county = "Tharaka Nithi" if county == "Tharaka" else county
    geom = f["geometry"]
    polys = [geom["coordinates"]] if geom["type"] == "Polygon" else geom["coordinates"]
    ring = max((p[0] for p in polys), key=len)
    lon, lat = (sum(p[k] for p in ring) / len(ring) for k in (0, 1))
    path = CACHE / f"{county.replace(' ', '_').replace(chr(39), '')}.json"
    print(f"{i}/{len(features)} {county}")
    if not path.exists():
        url = ("https://power.larc.nasa.gov/api/temporal/monthly/point?parameters=T2M,RH2M&community=AG"
               f"&longitude={lon:.4f}&latitude={lat:.4f}&start=1991&end=2024&format=JSON")
        part = path.with_suffix(".part")
        subprocess.run(["curl", "-sS", "-L", "--fail", "--max-time", "120", "-o", str(part), url], check=True)
        part.rename(path)
        time.sleep(1)
    values = json.loads(path.read_text())["properties"]["parameter"]
    for key, temp in values["T2M"].items():
        year, month = int(key[:4]), int(key[4:])
        humidity = values["RH2M"][key]
        if month <= 12 and temp > -900 and humidity > -900:  # 13 is the annual value
            rows.append({"county": county, "year": year, "month": month, "temp_c": temp, "humidity": humidity})

(ROOT / "data" / "processed").mkdir(parents=True, exist_ok=True)
pd.DataFrame(rows).to_csv(ROOT / "data" / "processed" / "county_temp_humidity_monthly.csv", index=False)
print(f"saved {len(rows)} monthly rows")