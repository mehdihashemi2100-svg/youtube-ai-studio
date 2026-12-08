from __future__ import annotations

import json
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest import mock

import shapefile
import prepare_natural_earth_data as natural_earth


class ReaderCloseTests(unittest.TestCase):
    def test_prepare_closes_shapefile_handles_before_temporary_directory_cleanup(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            source_base = root / "ne_110m_admin_0_countries"
            writer = shapefile.Writer(str(source_base), shapeType=shapefile.POLYGON)
            writer.field("NAME_EN", "C", size=80)
            for index in range(160):
                x = -170 + (index % 20) * 10
                y = -80 + (index // 20) * 15
                ring = [(x, y), (x + 2, y), (x + 2, y + 2), (x, y + 2), (x, y)]
                writer.poly([ring])
                writer.record(f"Sample Country {index:03d}")
            writer.close()

            archive = root / "natural-earth-fixture.zip"
            with zipfile.ZipFile(archive, "w", compression=zipfile.ZIP_DEFLATED) as zipped:
                for suffix in (".shp", ".shx", ".dbf"):
                    path = source_base.with_suffix(suffix)
                    zipped.write(path, arcname=path.name)

            real_reader = shapefile.Reader
            proxies = []

            class TrackingReader:
                def __init__(self, *args, **kwargs):
                    self.inner = real_reader(*args, **kwargs)
                    self.closed = False

                def __getattr__(self, name):
                    return getattr(self.inner, name)

                def close(self):
                    self.closed = True
                    self.inner.close()

            def make_reader(*args, **kwargs):
                proxy = TrackingReader(*args, **kwargs)
                proxies.append(proxy)
                return proxy

            asset_dir = root / "assets"
            with mock.patch.object(natural_earth, "ASSET_DIR", asset_dir), \
                 mock.patch.object(natural_earth, "_download", return_value=(archive, "a" * 64)), \
                 mock.patch.object(natural_earth.shapefile, "Reader", side_effect=make_reader):
                manifest = natural_earth.prepare()

            self.assertEqual(manifest["feature_count"], 160)
            self.assertEqual(manifest["license"], "Public domain")
            self.assertTrue(proxies)
            self.assertTrue(proxies[0].closed)
            self.assertTrue((asset_dir / "naturalearth_countries_110m.geojson").is_file())
            self.assertTrue((asset_dir / "NATURAL_EARTH_MANIFEST.json").is_file())


if __name__ == "__main__":
    unittest.main(verbosity=2)
