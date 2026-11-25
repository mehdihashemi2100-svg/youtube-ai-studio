from __future__ import annotations
import json
import tempfile
import unittest
from pathlib import Path
from PIL import Image, ImageDraw
from gis_map import load_country_rings, draw_natural_earth_world_map, dataset_status


class NaturalEarthMapTests(unittest.TestCase):
    def _fixture(self, path: Path):
        ring = [[-20,-10],[20,-10],[20,10],[-20,10],[-20,-10]]
        data = {"type":"FeatureCollection","features":[
            {"type":"Feature","properties":{"name":"Test Country"},"geometry":{"type":"Polygon","coordinates":[ring]}}
        ]}
        path.write_text(json.dumps(data), encoding="utf-8")

    def test_loads_country_polygon_features(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "world.geojson"; self._fixture(path)
            rings = load_country_rings(path)
            self.assertEqual(len(rings), 1)
            self.assertEqual(len(rings[0]), 5)
            self.assertTrue(dataset_status(path)["available"])

    def test_draws_country_shapes_to_image(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "world.geojson"; self._fixture(path)
            image = Image.new("RGBA", (480, 300), (0,0,0,255)); draw = ImageDraw.Draw(image, "RGBA")
            self.assertTrue(draw_natural_earth_world_map(draw, 240, 150, 100, (30,180,220), (250,170,80), path))
            self.assertGreater(len(set(image.getdata())), 1)

    def test_missing_dataset_reports_unavailable_not_fabricated(self):
        with tempfile.TemporaryDirectory() as tmp:
            status = dataset_status(Path(tmp) / "missing.geojson")
            self.assertFalse(status["available"])
            self.assertEqual(status["dataset"], "schematic fallback")


if __name__ == "__main__":
    unittest.main(verbosity=2)
