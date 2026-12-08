"""Download and package the Natural Earth 1:110m country boundaries for 2D maps.

Natural Earth data is public domain. The source archive is verified for shape
count and generated into a compact GeoJSON asset for the application.
"""
from __future__ import annotations
import hashlib
import json
import sys
import tempfile
import zipfile
from pathlib import Path

import requests
import shapefile  # pyshp, build-time conversion only

ROOT = Path(__file__).resolve().parent
ASSET_DIR = ROOT / "assets"
ZIP_NAME = "ne_110m_admin_0_countries.zip"
SHP_NAME = "ne_110m_admin_0_countries.shp"
SOURCES = (
    "https://naciscdn.org/naturalearth/110m/cultural/ne_110m_admin_0_countries.zip",
    "https://www.naturalearthdata.com/http//www.naturalearthdata.com/download/110m/cultural/ne_110m_admin_0_countries.zip",
)


def _download(target: Path) -> tuple[Path, str]:
    errors = []
    for url in SOURCES:
        temp = target.with_suffix(".zip.part")
        try:
            with requests.get(url, stream=True, timeout=(20, 120), headers={"User-Agent": "YouTubeAIStudio-MapData/1.0"}) as response:
                response.raise_for_status()
                digest = hashlib.sha256()
                total = 0
                with temp.open("wb") as stream:
                    for block in response.iter_content(256 * 1024):
                        if not block:
                            continue
                        total += len(block)
                        if total > 30 * 1024 * 1024:
                            raise RuntimeError("Natural Earth source archive exceeds the 30 MB safety limit.")
                        digest.update(block)
                        stream.write(block)
            if total < 20_000:
                raise RuntimeError("Natural Earth archive is unexpectedly small.")
            temp.replace(target)
            return target, digest.hexdigest()
        except Exception as exc:
            errors.append(f"{url}: {type(exc).__name__}: {exc}")
            temp.unlink(missing_ok=True)
    raise RuntimeError("Could not retrieve Natural Earth boundaries: " + " | ".join(errors))


def prepare() -> dict:
    ASSET_DIR.mkdir(parents=True, exist_ok=True)
    output = ASSET_DIR / "naturalearth_countries_110m.geojson"
    archive = ASSET_DIR / ZIP_NAME
    with tempfile.TemporaryDirectory(prefix="ne_countries_") as temp_dir:
        archive, archive_hash = _download(Path(temp_dir) / ZIP_NAME)
        with zipfile.ZipFile(archive) as zipped:
            members = [x for x in zipped.namelist() if Path(x).name.lower().endswith((".shp", ".shx", ".dbf", ".prj"))]
            if not any(Path(x).name == SHP_NAME for x in members):
                raise RuntimeError("The downloaded Natural Earth archive does not contain the expected countries shapefile.")
            base = Path(temp_dir).resolve()
            for member in zipped.infolist():
                destination = (base / member.filename).resolve()
                if destination != base and base not in destination.parents:
                    raise RuntimeError("Natural Earth archive contains an unsafe path; refusing extraction.")
            zipped.extractall(temp_dir)
        shp = next(Path(temp_dir).rglob(SHP_NAME))
        reader = shapefile.Reader(str(shp), encoding="utf-8")
        try:
            field_names = [x[0] for x in reader.fields[1:]]
            index = {name: i for i, name in enumerate(field_names)}
            name_field = next((x for x in ("NAME_EN", "ADMIN", "NAME", "SOVEREIGNT") if x in index), None)
            if name_field is None:
                raise RuntimeError("Natural Earth country name field is missing.")
            features = []
            for shape_record in reader.iterShapeRecords():
                record = shape_record.record
                name = str(record[index[name_field]] or "").strip()
                if not name:
                    continue
                geometry = shape_record.shape.__geo_interface__
                if geometry.get("type") not in ("Polygon", "MultiPolygon"):
                    continue
                features.append({"type": "Feature", "properties": {"name": name}, "geometry": geometry})
            if len(features) < 150:
                raise RuntimeError(f"Only {len(features)} country features were parsed; expected at least 150.")
        finally:
            # Close all .shp/.shx/.dbf handles before TemporaryDirectory removes them.
            # Windows refuses to delete an open DBF file (WinError 32).
            reader.close()
        geo = {"type": "FeatureCollection", "features": features}
        tmp_output = output.with_suffix(".geojson.tmp")
        tmp_output.write_text(json.dumps(geo, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
        tmp_output.replace(output)
    manifest = {
        "dataset": "Natural Earth Admin 0 Countries",
        "scale": "1:110m",
        "version": "5.1.1",
        "source_urls": list(SOURCES),
        "archive_sha256": archive_hash,
        "geojson_sha256": hashlib.sha256(output.read_bytes()).hexdigest(),
        "feature_count": len(features),
        "license": "Public domain",
        "boundary_policy": "Natural Earth default de facto boundaries; not a legal boundary adjudication.",
    }
    (ASSET_DIR / "NATURAL_EARTH_MANIFEST.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    (ASSET_DIR / "NATURAL_EARTH_LICENSE.txt").write_text(
        "Map dataset: Natural Earth Admin 0 Countries, 1:110m, version 5.1.1.\n"
        "License: Public domain / free for use in any type of project.\n"
        "Source: https://www.naturalearthdata.com/downloads/110m-cultural-vectors/\n"
        "Boundary depiction follows Natural Earth's default de facto policy and must not be treated as legal advice or an authoritative political determination.\n",
        encoding="utf-8")
    return manifest


if __name__ == "__main__":
    try:
        result = prepare()
        print(f"Prepared {result['feature_count']} Natural Earth country features; SHA256 {result['geojson_sha256']}")
    except Exception as exc:
        print(f"Natural Earth preparation failed: {type(exc).__name__}: {exc}", file=sys.stderr)
        raise SystemExit(1)
