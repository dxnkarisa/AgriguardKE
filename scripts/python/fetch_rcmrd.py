"""Download pest and disease surveillance layers from the RCMRD Geoportal (GeoNode).

Finds datasets tagged ppfsd (Crop Pest and Diseases), keeps at most MAX_DATASETS,
saves each as CSV (with longitude and latitude for point layers) and writes a catalogue.
Output: data/raw/rcmrd/<layer>.csv and data/raw/rcmrd/catalogue.csv

Some layers need a sign-in or a licence from PPFSD. If so, set RCMRD_USER and RCMRD_PASS.
"""
import os
import re
import time
from pathlib import Path

import pandas as pd
import requests

BASE = "https://geoportal.rcmrd.org"
KEYWORD = "ppfsd"
MAX_DATASETS = 35
OUT = Path(__file__).resolve().parents[2] / "data" / "raw" / "rcmrd"

# Used only to label each layer by crop; layers matching none are kept as "other"
CROPS = ["maize", "beans", "potato", "sorghum", "millet", "cowpea", "green gram", "mung bean",
         "sweet potato", "cassava", "wheat", "rice", "banana", "tomato", "cabbage", "kale",
         "onion", "coffee", "tea", "sugarcane", "sugar cane", "avocado", "mango", "citrus",
         "pigeon pea", "groundnut", "sunflower", "cotton", "pyrethrum", "macadamia"]

session = requests.Session()
if os.environ.get("RCMRD_USER") and os.environ.get("RCMRD_PASS"):
    session.auth = (os.environ["RCMRD_USER"], os.environ["RCMRD_PASS"])


def get(url, **kwargs):
    for attempt in range(4):
        try:
            r = session.get(url, timeout=120, **kwargs)
            if r.status_code in (401, 403):
                raise SystemExit(f"{r.status_code} from {url}: sign-in or licence needed "
                                 "(set RCMRD_USER and RCMRD_PASS, or ask PPFSD for access).")
            r.raise_for_status()
            return r
        except requests.RequestException as exc:
            if attempt == 3:
                raise
            print(f"  retrying after {exc}")
            time.sleep(5 * 2 ** attempt)


def find_datasets():
    """Page through the GeoNode API for datasets with the ppfsd keyword."""
    url = f"{BASE}/api/v2/datasets/"
    params = {"filter{keywords.slug.in}": KEYWORD, "page_size": 50, "page": 1}
    found = []
    while len(found) < MAX_DATASETS:
        data = get(url, params=params).json()
        found += data.get("datasets", [])
        if not data.get("links", {}).get("next"):
            break
        params["page"] += 1
    return found[:MAX_DATASETS]


def crop_of(text):
    text = text.lower()
    return next((c for c in CROPS if c in text), "other")


def download(layer):
    """Fetch every feature of a layer through the GeoServer WFS service."""
    r = get(f"{BASE}/geoserver/ows", params={
        "service": "WFS", "version": "1.0.0", "request": "GetFeature",
        "typeName": layer, "outputFormat": "application/json"})
    rows = []
    for f in r.json().get("features", []):
        row = dict(f.get("properties") or {})
        geom = f.get("geometry") or {}
        if geom.get("type") == "Point":
            row["longitude"], row["latitude"] = geom["coordinates"][:2]
        rows.append(row)
    return pd.DataFrame(rows)


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    datasets = find_datasets()
    print(f"found {len(datasets)} datasets tagged '{KEYWORD}'")
    catalogue = []
    for d in datasets:
        layer = d.get("alternate") or ""
        title = d.get("title") or layer
        text = f"{title} {d.get('abstract') or ''}"
        entry = {"layer": layer, "title": title, "crop": crop_of(text), "rows": 0, "status": ""}
        print(f"- {title} ({layer})")
        try:
            df = download(layer)
            entry["rows"] = len(df)
            entry["columns"] = ", ".join(df.columns)
            if len(df):
                name = re.sub(r"[^A-Za-z0-9_-]+", "_", layer.split(":")[-1])
                df.to_csv(OUT / f"{name}.csv", index=False)
            entry["status"] = "saved" if len(df) else "empty"
        except Exception as exc:  # keep going: one bad layer should not stop the rest
            entry["status"] = f"failed: {exc}"
        print(f"  {entry['status']}, {entry['rows']} rows")
        catalogue.append(entry)
        time.sleep(1)
    pd.DataFrame(catalogue).to_csv(OUT / "catalogue.csv", index=False)
    print(f"catalogue saved to {OUT / 'catalogue.csv'}")


if __name__ == "__main__":
    main()