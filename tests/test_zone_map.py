"""Zone map asset tests.

Power BI's Shape Map fails silently: bind a TopoJSON whose key property is
missing or misnamed and the visual renders an empty grey outline with no error.
These tests assert the two things that cause that, plus the size ceiling beyond
which the visual stops being usable.

Assets are built by `python scripts/build_zone_map.py` and skipped here when
absent, so the suite never depends on a download.
"""
import csv
import json
from pathlib import Path

import pytest

from conftest import require, scalar

MAPS = Path(__file__).resolve().parents[1] / "reports" / "maps"
TOPOJSON = MAPS / "taxi_zones.topojson"
CENTROIDS = MAPS / "zone_centroids.csv"

# The property Shape Map binds on, and the join key to dim_zone.
KEY = "LocationID"

# Shape Map degrades badly past roughly 1 MB.
MAX_MB = 1.0

# The TLC shapefile has no polygon for the two catch-all location ids.
NON_PLACE_IDS = {264, 265}

needs_assets = pytest.mark.skipif(
    not (TOPOJSON.exists() and CENTROIDS.exists()),
    reason="map assets absent — run: python scripts/build_zone_map.py",
)


@pytest.fixture(scope="module")
def topo():
    return json.loads(TOPOJSON.read_text(encoding="utf-8"))


@pytest.fixture(scope="module")
def geometries(topo):
    layer = next(iter(topo["objects"].values()))
    return layer["geometries"]


@pytest.fixture(scope="module")
def centroid_ids():
    with CENTROIDS.open(encoding="utf-8") as fh:
        return {int(r["location_id"]) for r in csv.DictReader(fh)}


@needs_assets
def test_topojson_is_a_topology(topo):
    assert topo.get("type") == "Topology"
    assert topo.get("objects"), "no objects — nothing for Shape Map to bind to"


@needs_assets
def test_every_geometry_carries_the_key_property(geometries):
    """The silent-failure case: a missing key renders a blank map, no error."""
    missing = [g for g in geometries if KEY not in g.get("properties", {})]
    assert not missing, f"{len(missing)} geometries without '{KEY}'"


@needs_assets
def test_key_property_is_an_integer(geometries):
    """Shape Map matches on exact value. An integer key in the model will not
    bind to a string key in the geometry, and the failure is again silent."""
    for g in geometries[:20]:
        assert isinstance(g["properties"][KEY], int)


@needs_assets
def test_location_ids_are_unique(geometries):
    ids = [g["properties"][KEY] for g in geometries]
    assert len(ids) == len(set(ids))


@needs_assets
def test_file_stays_under_the_shape_map_ceiling():
    size_mb = TOPOJSON.stat().st_size / 1024 / 1024
    assert size_mb < MAX_MB, (
        f"{size_mb:.2f} MB exceeds {MAX_MB} MB — re-run build_zone_map.py "
        f"with a larger --tolerance")


@needs_assets
def test_coordinates_are_wgs84(topo):
    """The TLC ships EPSG:2263 in survey feet, where coordinates run to six
    figures. Forgetting to reproject produces a map that renders nothing."""
    transform = topo.get("transform")
    assert transform, "no transform — output is not quantised"
    tx, ty = transform["translate"]
    assert -75 < tx < -73, f"longitude origin {tx} is not near New York"
    assert 40 < ty < 41.5, f"latitude origin {ty} is not near New York"


@needs_assets
def test_geometry_matches_the_centroid_file(geometries, centroid_ids):
    geo_ids = {g["properties"][KEY] for g in geometries}
    assert geo_ids == centroid_ids


@needs_assets
def test_the_non_place_zones_have_no_geometry(centroid_ids):
    """Independent confirmation of a data-quality finding.

    Silver flagged 264 (Unknown) and 265 (Outside of NYC) as `is_real_place =
    FALSE`, inferred from the lookup CSV alone. The TLC shapefile has no polygon
    for either — the geography agrees, from a separate source.
    """
    assert not (NON_PLACE_IDS & centroid_ids)


@needs_assets
def test_every_mapped_zone_exists_in_the_dimension(con, tables, centroid_ids):
    """A geometry with no matching dimension row is a shape that can never be
    coloured. The reverse is expected — see the previous test."""
    require(tables, "dim_zone")
    dim_ids = {r[0] for r in con.sql(
        "SELECT location_id FROM dim_zone WHERE zone_sk <> -1").fetchall()}
    assert centroid_ids <= dim_ids, f"unmapped: {sorted(centroid_ids - dim_ids)}"


@needs_assets
def test_unmappable_trip_share_is_recorded(con, tables, centroid_ids):
    """Trips whose pickup zone has no polygon cannot appear on the choropleth.
    The share is small, but the map is wrong by exactly this much and the report
    has to say so rather than quietly dropping them."""
    require(tables, "fact_trip", "dim_zone")
    ids = ",".join(str(i) for i in sorted(NON_PLACE_IDS))
    unmappable = scalar(con, f"""
        SELECT COUNT(*) FROM fact_trip f
        JOIN dim_zone z ON z.zone_sk = f.pickup_zone_sk
        WHERE z.location_id IN ({ids})""")
    total = scalar(con, "SELECT COUNT(*) FROM fact_trip")
    share = unmappable / total
    assert share < 0.01, f"{share:.2%} of trips are unmappable — expected well under 1%"
