"""Viewing aids preserve every source pixel, including crop boundaries."""
import importlib.util
import json
from pathlib import Path
import tempfile
import unittest

from PIL import Image
from benchmark._core import IntegrityError, canonical, sha256
from benchmark.data.review import validate_viewing_preview


ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location("display_previews", ROOT / "audit-handoff/display_previews.py")
preview = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(preview)


class LosslessDisplayPreviewTest(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.blinded = Path(self.temp.name) / "blinded"
        self.source = self.blinded / "images/source.png"
        self.source.parent.mkdir(parents=True)
        image = Image.new("RGB", (17, 23))
        image.putdata([(i % 251, i * 7 % 251, i * 13 % 251) for i in range(17 * 23)])
        image.save(self.source)
        source_sha = sha256(self.source.read_bytes())
        opaque = self.source.with_name(source_sha[:24] + ".png")
        self.source.rename(opaque)
        self.source = opaque
        self.proof = preview.create_preview(self.source)
        self.path = self.blinded / self.proof["manifest_file"]

    def test_uneven_dimensions_cover_every_original_pixel_without_changing_source(self):
        original = self.source.read_bytes()
        proof = preview.verify_preview(self.blinded, self.source, self.path)
        self.assertEqual(len(proof["tile_files"]), 12)
        self.assertEqual(self.source.read_bytes(), original)
        self.assertEqual(proof["manifest"]["source_size"], [17, 23])

    def test_tile_byte_tampering_is_detected(self):
        tile = self.blinded / self.proof["tile_files"][0]
        tile.write_bytes(tile.read_bytes() + b"changed")
        with self.assertRaisesRegex(ValueError, "crop bytes changed"):
            preview.verify_preview(self.blinded, self.source, self.path)

    def test_gap_or_overlap_cannot_be_claimed_as_full_coverage(self):
        value = json.loads(self.path.read_bytes())
        value["tiles"].pop()
        self.path.write_text(json.dumps(value), encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "cover every"):
            preview.verify_preview(self.blinded, self.source, self.path)
        value = self.proof["manifest"]
        value["tiles"].append(value["tiles"][0])
        self.path.write_text(json.dumps(value), encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "overlap"):
            preview.verify_preview(self.blinded, self.source, self.path)

    def test_public_package_can_verify_tiles_without_shipping_duplicate_images(self):
        proof = self.proof
        proof["manifest_content_sha256"] = sha256((canonical(proof["manifest"]) + "\n").encode())
        source_sha = sha256(self.source.read_bytes())
        manifest = {self.source.relative_to(self.blinded).as_posix(): source_sha}
        self.assertEqual(validate_viewing_preview(self.blinded, manifest, proof), source_sha)
        proof["tile_rgb_sha256"][0] = "0" * 64
        with self.assertRaisesRegex(IntegrityError, "original pixels"):
            validate_viewing_preview(self.blinded, manifest, proof)


if __name__ == "__main__":
    unittest.main()
