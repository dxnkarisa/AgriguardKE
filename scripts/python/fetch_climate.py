"""Download daily climate (Open-Meteo) per county and total it by year and rain season."""
import json
import subprocess
import time
from pathlib import Path
from urllib.parse import urlencode

import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
RAW = ROOT / "data" / "raw"
CACHE = RAW / "open_meteo_cache"
PROC = ROOT / "data" / "processed"
START, END = "1991-01-01", "2024-12-31"


def centroid(geom):
    """Average of the points on the county's largest outline."""
    polys = [geom["coordinates"]] if geom["type"] == "Polygon" else geom["coordinates"]
    ring = max((p[0] for p in polys), key=len)
    return sum(p[1] for p in ring) / len(ring), sum(p[0] for p in ring) / len(ring)


def daily(county, lat, lon):
    path = CACHE / f"{county.replace(' ', '_').replace(chr(39), '')}_{START}_{END}.json"
    if path.exists():
        return json.loads(path.read_text())["daily"]
    url = "https://archive-api.open-meteo.com/v1/archive?" + urlencode({
        "latitude": round(lat, 4), "longitude": round(lon, 4),
        "start_date": START, "end_date": END, "timezone": "Africa/Nairobi",
        "daily": "precipitation_sum,temperature_2m_mean"})
    for attempt in range(8):
        result = subprocess.run(["curl", "-sS", "-L", "--fail", "--max-time", "120", url],
                                capture_output=True, text=True)
        if result.returncode == 0:
            path.write_text(result.stdout)
            time.sleep(2)
            return json.loads(result.stdout)["daily"]
        wait = min(60, 5 * 2 ** attempt)
        print(f"  {county}: {result.stderr.strip()} (retry in {wait}s)")
        time.sleep(wait)
    raise SystemExit(f"Download failed at {county}. Wait a while and run again.")


CACHE.mkdir(parents=True, exist_ok=True)
PROC.mkdir(parents=True, exist_ok=True)
features = json.loads((RAW / "geoBoundaries-KEN-ADM1.geojson").read_text(encoding="utf-8"))["features"]
tables = []
for i, f in enumerate(features, 1):
    county = f["properties"]["shapeName"]
    county = "Tharaka Nithi" if county == "Tharaka" else county
    print(f"{i}/{len(features)} {county}")
    d = pd.DataFrame(daily(county, *centroid(f["geometry"])))
    d["time"] = pd.to_datetime(d["time"])
    year, month = d["time"].dt.year, d["time"].dt.month
    rain = d["precipitation_sum"]
    t = pd.DataFrame({
        "annual_rain_mm": rain.groupby(year).sum(),
        "long_rain_mm": rain[month.isin([3, 4, 5])].groupby(year).sum(),
        "short_rain_mm": rain[month.isin([10, 11, 12])].groupby(year).sum(),
        "mean_temp_c": d["temperature_2m_mean"].groupby(year).mean(),
    }).round(2)
    tables.append(t.rename_axis("year").reset_index().assign(county=county))

pd.concat(tables).to_csv(PROC / "county_climate_yearly.csv", index=False)
print("saved county_climate_yearly.csv")
