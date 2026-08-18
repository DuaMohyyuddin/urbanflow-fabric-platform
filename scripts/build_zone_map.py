"""Build the TLC taxi-zone map assets for Power BI.

Produces two artefacts, because Shape Map is a preview visual and a report
should not depend on a single preview feature:

    reports/maps/taxi_zones.topojson   choropleth geometry for Shape Map
    reports/maps/zone_centroids.csv    lat/lon per zone, for a bubble map

Why a conversion step exists at all
-----------------------------------
Power BI's Shape Map accepts **TopoJSON only**, and the TLC publishes a
shapefile in EPSG:2263 (NY State Plane, feet). Three things have to happen:
reproject to WGS84, simplify to a size the visual will actually render, and
convert to TopoJSON with a property name the report can bind to.

Size is the constraint that bites. Shape Map degrades badly above roughly 1 MB;
the raw zone geometry is an order of magnitude larger. `--tolerance` controls
simplification and the script reports the resulting file size so the trade-off
between fidelity and render performance is a measured decision.

Usage
-----
    python scripts/build_zone_map.py                # default tolerance
    python scripts/build_zone_map.py --tolerance 0.0003
    python scripts/build_zone_map.py --keep-geojson # also emit WGS84 GeoJSON
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data" / "raw"
OUT = ROOT / "reports" / "maps"

# The TLC shapefile, same CloudFront host as the trip data.
SHAPEFILE_URL = "https://d37ci6vzurychx.cloudfront.net/misc/taxi_zones.zip"
SHAPEFILE_ZIP = RAW / "taxi_zones.zip"

# Shape Map binds on a single property. LocationID is the join key to dim_zone.
KEY_PROPERTY = "LocationID"

# Default simplification, in degrees. ~0.0002 deg is roughly 20 m at this
# latitude — well below what is visible at borough zoom, and it takes the file
# from tens of MB to something Shape Map renders without complaint.
DEFAULT_TOLERANCE = 0.0002

# Shape Map's practical ceiling. Not a hard limit, but rendering degrades
# noticeably beyond it.
SIZE_WARN_MB = 1.0


def download_shapefile() -> Path:
    """Fetch the TLC zone shapefile. Idempotent — skips if already present."""
    if SHAPEFILE_ZIP.exists():
        print(f"skip     {SHAPEFILE_ZIP.name} ({SHAPEFILE_ZIP.stat().st_size / 1024:,.0f} KB)")
        return SHAPEFILE_ZIP

    import requests

    RAW.mkdir(parents=True, exist_ok=True)
    print(f"fetching {SHAPEFILE_URL}")
    response = requests.get(SHAPEFILE_URL, timeout=120)
    response.raise_for_status()
    SHAPEFILE_ZIP.write_bytes(response.content)
    print(f"saved    {SHAPEFILE_ZIP.name} ({len(response.content) / 1024:,.0f} KB)")
    return SHAPEFILE_ZIP


def find_shapefile(zip_path: Path) -> str:
    """Locate the .shp inside the archive.

    The TLC nests the shapefile in a taxi_zones/ directory, so pointing GDAL at
    the archive root fails with an unhelpful "not recognized as being in a
    supported file format". Resolve the inner path rather than hard-coding it.
    """
    import zipfile

    with zipfile.ZipFile(zip_path) as archive:
        shp = [n for n in archive.namelist() if n.lower().endswith(".shp")]

    if not shp:
        raise SystemExit(f"no .shp found inside {zip_path.name}")
    if len(shp) > 1:
        print(f"note     {len(shp)} shapefiles in archive, using {shp[0]}")

    return shp[0]


def load_zones(path: Path):
    """Read the shapefile and reproject to WGS84.

    The TLC ships EPSG:2263 (NY State Plane Long Island, US survey feet).
    Every web map expects EPSG:4326. Skipping this step produces a map whose
    coordinates are in the hundreds of thousands and renders nothing.
    """
    import geopandas as gpd

    inner = find_shapefile(path)
    zones = gpd.read_file(f"zip://{path}!{inner}")
    print(f"read     {len(zones)} zones from {inner}, CRS {zones.crs}")

    zones = zones.to_crs(epsg=4326)
    print(f"reproj   -> {zones.crs}")

    # Repair any invalid rings before simplifying; a few TLC polygons
    # self-intersect and shapely will otherwise propagate the error.
    invalid = (~zones.geometry.is_valid).sum()
    if invalid:
        zones["geometry"] = zones.geometry.buffer(0)
        print(f"repaired {invalid} invalid geometries")

    return zones


def build_centroids(zones, out_path: Path) -> None:
    """Emit one representative point per zone.

    representative_point() rather than centroid(): a centroid can fall outside
    a concave or multipart polygon, which puts a bubble in the water off Staten
    Island. representative_point() is guaranteed to be inside the shape.
    """
    import pandas as pd

    points = zones.geometry.representative_point()
    frame = pd.DataFrame({
        "location_id": zones[KEY_PROPERTY].astype(int),
        "zone": zones["zone"],
        "borough": zones["borough"],
        "latitude": points.y.round(6),
        "longitude": points.x.round(6),
    }).sort_values("location_id")

    out_path.parent.mkdir(parents=True, exist_ok=True)
    frame.to_csv(out_path, index=False)
    print(f"wrote    {out_path.name} ({len(frame)} zones)")


def build_topojson(zones, out_path: Path, tolerance: float) -> float:
    """Simplify, quantise and write TopoJSON. Returns the size in MB."""
    import topojson as tp

    # Keep only what the report binds to. Every extra attribute is repeated
    # per feature in the output and inflates a file that is already too large.
    slim = zones[[KEY_PROPERTY, "zone", "borough", "geometry"]].copy()
    slim[KEY_PROPERTY] = slim[KEY_PROPERTY].astype(int)

    topo = tp.Topology(
        slim,
        prequantize=1_000_000,   # snap coordinates to a grid before arc dedup
        topoquantize=True,
        toposimplify=tolerance,  # simplify shared arcs, so borders stay aligned
        shared_coords=False,
    )

    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(topo.to_json(), encoding="utf-8")

    size_mb = out_path.stat().st_size / 1024 / 1024
    print(f"wrote    {out_path.name} ({size_mb:.2f} MB, tolerance={tolerance})")
    return size_mb


def verify(topojson_path: Path, expected_zones: int) -> bool:
    """Check the output is something Shape Map can actually bind to.

    A TopoJSON that parses is not necessarily one that renders. The two things
    that silently produce a blank map are a missing key property and a zone
    count that does not match the dimension.
    """
    data = json.loads(topojson_path.read_text(encoding="utf-8"))
    ok = True

    if data.get("type") != "Topology":
        print("FAIL     root type is not 'Topology'")
        ok = False

    objects = data.get("objects", {})
    if not objects:
        print("FAIL     no objects in topology")
        return False

    layer = next(iter(objects.values()))
    geometries = layer.get("geometries", [])
    print(f"verify   layer '{next(iter(objects))}' with {len(geometries)} geometries")

    if len(geometries) != expected_zones:
        print(f"FAIL     {len(geometries)} geometries, expected {expected_zones}")
        ok = False

    missing_key = [g for g in geometries if KEY_PROPERTY not in g.get("properties", {})]
    if missing_key:
        print(f"FAIL     {len(missing_key)} geometries without '{KEY_PROPERTY}'")
        ok = False
    else:
        sample = geometries[0]["properties"]
        print(f"verify   key property present, sample: {sample}")

    return ok


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--tolerance", type=float, default=DEFAULT_TOLERANCE,
                        help="simplification tolerance in degrees")
    parser.add_argument("--keep-geojson", action="store_true",
                        help="also write the reprojected GeoJSON")
    args = parser.parse_args()

    zip_path = download_shapefile()
    zones = load_zones(zip_path)

    build_centroids(zones, OUT / "zone_centroids.csv")

    if args.keep_geojson:
        geojson_path = OUT / "taxi_zones_wgs84.geojson"
        zones.to_file(geojson_path, driver="GeoJSON")
        print(f"wrote    {geojson_path.name} "
              f"({geojson_path.stat().st_size / 1024 / 1024:.1f} MB)")

    topo_path = OUT / "taxi_zones.topojson"
    size_mb = build_topojson(zones, topo_path, args.tolerance)

    print()
    if not verify(topo_path, expected_zones=len(zones)):
        print("\nverification failed — do not bind this file to a visual")
        return 1

    if size_mb > SIZE_WARN_MB:
        print(f"\nWARNING  {size_mb:.2f} MB exceeds the ~{SIZE_WARN_MB} MB point where "
              f"Shape Map slows down.\n         Re-run with a larger --tolerance.")

    print("\nok")
    return 0


if __name__ == "__main__":
    sys.exit(main())
