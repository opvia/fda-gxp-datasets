"""Tests for scripts/provenance.py and the datapackage.json that it writes."""

import datetime
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import provenance  # noqa: E402


class CommittedFileTest(unittest.TestCase):
    def test_datapackage_json_matches_the_data_files(self):
        committed = (ROOT / provenance.DESCRIPTOR).read_text(encoding="utf-8")
        current = provenance.render()
        if committed != current:
            before, after = ({r["path"]: r for r in json.loads(t)["resources"]} for t in (committed, current))
            changed = sorted(path for path in {*before, *after} if before.get(path) != after.get(path))
            self.fail(
                "datapackage.json is out of date. Run `python3 scripts/provenance.py` and commit the result. "
                f"Changed: {', '.join(changed) or 'the text above the file list'}"
            )

    def test_every_entry_is_complete(self):
        for resource in provenance.build()["resources"]:
            with self.subTest(resource["path"]):
                self.assertIn(
                    resource["kind"], (provenance.RECORDS, provenance.SUMMARY, provenance.REFERENCE)
                )
                for field in ("title", "description", "authority", "sources", "method", "limitations", "terms"):
                    self.assertTrue(resource[field], field)
                for link in resource["sources"] + resource["terms"]:
                    self.assertTrue(link["title"])
                    self.assertRegex(link["path"], r"^https://\S+$")
                if resource["asOf"] != "unknown":
                    datetime.date.fromisoformat(resource["asOf"])


class BuildTest(unittest.TestCase):
    """Two made-up files in a temporary folder."""

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.data = self.root / "data"
        self.data.mkdir()
        (self.data / "rows.csv").write_bytes(b"abc")
        (self.data / "rows.json").write_text('{"lastUpdated": "2026-01-02"}')
        self.dataset = {
            "title": "Rows", "authority": ["FDA"], "sources": [], "terms": [], "method": "Copied.",
            "limitations": [],
            "files": {"rows.csv": (provenance.RECORDS, "Rows"), "rows.json": (provenance.RECORDS, "Rows")},
        }  # fmt: skip
        patcher = mock.patch.object(provenance, "DATASETS", [self.dataset])
        patcher.start()
        self.addCleanup(patcher.stop)

    def resource(self, name):
        return next(r for r in provenance.build(self.root)["resources"] if r["name"] == name)

    def test_records_the_size_and_checksum(self):
        # The SHA-256 of "abc" is the first example in FIPS 180-4.
        digest = "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad"
        self.assertEqual(self.resource("rows.csv")["hash"], f"sha256:{digest}")
        self.assertEqual(self.resource("rows.csv")["bytes"], 3)
        (self.data / "rows.csv").write_bytes(b"abd")
        self.assertNotEqual(self.resource("rows.csv")["hash"], f"sha256:{digest}")

    def test_takes_the_date_from_the_dataset_itself(self):
        self.assertEqual(self.resource("rows.csv")["asOf"], "2026-01-02")
        (self.data / "rows.json").write_text('{"downloaded": "2026-03-04"}')
        self.assertEqual(self.resource("rows.csv")["asOf"], "2026-03-04")

    def test_uses_the_given_date_or_unknown_if_the_dataset_has_none(self):
        (self.data / "rows.json").write_text("{}")
        self.assertEqual(self.resource("rows.csv")["asOf"], "unknown")
        self.dataset["as_of"] = "2026-05-06"
        self.assertEqual(self.resource("rows.csv")["asOf"], "2026-05-06")

    def test_stops_if_a_file_has_no_entry(self):
        (self.data / "extra.csv").write_text("a\n")
        with self.assertRaisesRegex(SystemExit, "data/extra.csv has no entry"):
            provenance.build(self.root)

    def test_stops_if_a_listed_file_is_missing(self):
        (self.data / "rows.csv").unlink()
        with self.assertRaisesRegex(SystemExit, "data/rows.csv does not exist"):
            provenance.build(self.root)

    def test_stops_if_a_file_is_listed_twice(self):
        provenance.DATASETS.append({**self.dataset, "files": {"rows.csv": (provenance.SUMMARY, "Rows")}})
        with self.assertRaisesRegex(SystemExit, "data/rows.csv is listed twice"):
            provenance.build(self.root)


if __name__ == "__main__":
    unittest.main()
