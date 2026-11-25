"""Lightweight Natural Earth polygon map renderer for Pillow animations."""
from __future__ import annotations
import json
from pathlib import Path
from typing import Any

COUNTRY_DATA_PATH = Path(__file__).resolve().parent / "assets" / "naturalearth_countries_110m.geojson"
_CACHE: dict[str, Any] = {"path": None, "rings": None, "features": 0}


def load_country_rings(path: str | Path | None = None) -> list[list[tuple[float, float]]]:
    target = Path(path) if path else COUNTRY_DATA_PATH
    try:
        resolved = str(target.resolve())
    except OSError:
        return []
    if _CACHE["path"] == resolved and _CACHE["rings"] is not None:
        return _CACHE["rings"]
    if not target.is_file():
        return []
    try:
        data = json.loads(target.read_text(encoding="utf-8"))
        if data.get("type") != "FeatureCollection":
            return []
        rings: list[list[tuple[float, float]]] = []
        for feature in data.get("features", []):
            geom = feature.get("geometry") or {}
            kind, coords = geom.get("type"), geom.get("coordinates") or []
            polygons = [coords] if kind == "Polygon" else coords if kind == "MultiPolygon" else []
            for polygon in polygons:
                if not polygon:
                    continue
                # Draw only exterior rings; internal rings/holes are omitted at 110m scale.
                raw_ring = polygon[0]
                if len(raw_ring) < 4:
                    continue
                ring = []
                for point in raw_ring:
                    if len(point) < 2:
                        continue
                    lon, lat = float(point[0]), float(point[1])
                    if -181 <= lon <= 181 and -91 <= lat <= 91:
                        ring.append((lon, lat))
                if len(ring) >= 4:
                    rings.append(ring)
        _CACHE.update({"path": resolved, "rings": rings, "features": len(data.get("features", []))})
        return rings
    except (OSError, ValueError, TypeError, KeyError):
        return []


def draw_natural_earth_world_map(draw: Any, cx: int, cy: int, scale: float, accent: tuple[int, int, int],
                                 warm: tuple[int, int, int], path: str | Path | None = None) -> bool:
    """Draw actual Natural Earth country polygons; return False when data is not installed."""
    rings = load_country_rings(path)
    if not rings:
        return False
    map_width = 2.25 * scale
    map_height = 1.12 * scale
    def project(point: tuple[float, float]) -> tuple[int, int]:
        lon, lat = point
        lat = max(-85.0, min(85.0, lat))
        return (int(cx + lon / 360.0 * map_width), int(cy - lat / 170.0 * map_height))
    for ring in rings:
        points = [project(p) for p in ring]
        if len(points) < 4:
            continue
        # Low-alpha fill + high-contrast border keeps the map readable on dark themes.
        draw.polygon(points, fill=(*accent, 42), outline=(*accent, 205))
        draw.line(points, fill=(*warm, 48), width=1, joint="curve")
    # Graticule is explicitly a visual coordinate aid, not a thematic data layer.
    left, right = int(cx - map_width / 2), int(cx + map_width / 2)
    top, bottom = int(cy - map_height / 2), int(cy + map_height / 2)
    for lon in (-120, -60, 0, 60, 120):
        x = int(cx + lon / 360.0 * map_width)
        draw.line((x, top, x, bottom), fill=(*accent, 24), width=1)
    for lat in (-60, -30, 0, 30, 60):
        y = int(cy - lat / 170.0 * map_height)
        draw.line((left, y, right, y), fill=(*accent, 24), width=1)
    return True


def dataset_status(path: str | Path | None = None) -> dict[str, Any]:
    rings = load_country_rings(path)
    return {"available": bool(rings), "polygon_rings": len(rings),
            "features": int(_CACHE.get("features", 0)),
            "dataset": "Natural Earth Admin 0 Countries 1:110m" if rings else "schematic fallback"}
