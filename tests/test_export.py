"""Tests for scripts/export_from_site.py. They export made-up records to a temporary folder."""

import contextlib
import csv
import io
import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import export_from_site as export  # noqa: E402

EU_UK, OUTSOURCING, RECALLS = "eu-uk-gmp-data.json", "fda-503b-data.json", "fda-recalls-data.json"


def report(ref, actions="Prohibition of supply No batches to be supplied.", **changes):
    """A report as the input holds it. Its own action code is wrong on purpose."""
    return {
        "id": f"eu-{ref}-maker", "src": export.EMA, "rn": f"NCR/{ref}", "ref": ref, "m": f"Maker {ref}",
        "ctry": "India", "ctrySlug": "india", "auth": "Italian Medicines Agency",
        "issDt": "2026-01-02", "inspDt": "2025-12-01", "pt": ["Human Medicinal Products"],
        "d": ["cross-contamination-premises"], "act": ["cep-suspension"], "nat": "Pests in the warehouse.",
        "actTxt": actions, "srcUrl": "https://example.org", **changes,
    }  # fmt: skip


def eu_uk(*reports):
    uk = sum(r["src"] == export.MHRA for r in reports)
    return {
        "lastUpdated": "2026-01-03", "eudraSource": "EudraGMDP", "eudraSourceUrl": "https://example.org",
        "mhraSource": "MHRA", "mhraSourceUrl": "https://example.org", "mhraRegister": {"totalRecords": 9},
        "totalNcrs": len(reports), "euNcrCount": len(reports) - uk, "ukMhraNcrCount": uk,
        "deficiencies": [{"slug": s} for s in ("sterility-assurance-annex-1", "cross-contamination-premises")],
        "reports": list(reports),
    }  # fmt: skip


def facility(name, state="NJ", **changes):
    return {
        "name": name, "city": "Somerset", "stateCode": state, "stateName": "New Jersey",
        "initialRegistration": "5/1/2025", "mostRecentRegistration": "10/21/2026", "lastInspection": "11/20/2026",
        "form483Issued": "Yes", "recallConducted": "N/A", "inspectionAction": "Open", "sterileFromBulk": "Yes",
        **changes,
    }  # fmt: skip


def cause(slug, total):
    return {
        "slug": slug, "area": "Drugs", "name": slug.title(), "cfrSlug": "21-cfr-211-192",
        "classI": 1, "classII": total - 1, "classIII": 0, "total": total,
    }  # fmt: skip


class ExportTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.source, self.data = Path(folder.name, "source"), Path(folder.name, "data")
        self.source.mkdir()
        self.data.mkdir()
        for name in (*export.OUTPUTS, "fda-maude-summary.json"):
            (self.data / name).write_text("published earlier")
        self.inputs = {
            EU_UK: eu_uk(report("1"), report("2")),
            OUTSOURCING: {
                "source": "FDA", "sourceUrl": "https://example.org", "downloaded": "2026-12-17",
                "total": 3, "statesCount": 2,
                "facilities": [facility("Hyalo Technologies"), facility("Beta", "TX"), facility("Gamma", "")],
            },  # fmt: skip
            RECALLS: {
                "lastUpdated": "2026-11-18", "window": "2023-01-01 to 2026-11-18",
                "totals": {"Drugs": {"2026": {"total": 40}}, "Devices": {"2026": {"total": 1200}}},
                "causes": [cause("cgmp-deviations", 30), cause("contamination", 20)],
            },  # fmt: skip
        }

    def files(self):
        return {path.name: path.read_text() if path.is_file() else None for path in self.data.iterdir()}

    def export(self):
        for name, dataset in self.inputs.items():
            (self.source / name).write_text(json.dumps(dataset))
        with contextlib.redirect_stdout(io.StringIO()):
            export.main(["--source-dir", str(self.source), "--data-dir", str(self.data)])

    def assertStops(self, problem):
        before = self.files()
        with self.assertRaisesRegex(Exception, problem):
            self.export()
        self.assertEqual(self.files(), before, "an export that stops must leave data/ as it was")

    def rows(self, name="eu-uk-gmp-ncrs.csv"):
        with (self.data / name).open(encoding="utf-8", newline="") as f:
            return list(csv.DictReader(f))

    def summary(self, name="eu-uk-gmp-summary.json"):
        return json.loads((self.data / name).read_text(encoding="utf-8"))

    def export_reports(self, *reports):
        self.inputs[EU_UK] = eu_uk(*reports)
        self.export()
        return self.rows()

    # All files together

    def test_replaces_its_own_files_and_no_others(self):
        self.export()
        files = self.files()
        self.assertEqual(files.pop("fda-maude-summary.json"), "published earlier")
        self.assertEqual(sorted(files), sorted(export.OUTPUTS))
        self.assertNotIn("published earlier", files.values())

    def test_a_bad_record_in_any_input_changes_nothing(self):
        for name, record in ((EU_UK, "reports"), (OUTSOURCING, "facilities"), (RECALLS, "causes")):
            with self.subTest(name):
                last = self.inputs[name][record][-1]
                self.inputs[name][record][-1] = {}
                self.assertStops("")
                self.inputs[name][record][-1] = last

    # EU and UK non-compliance reports

    def test_actions_follow_the_headings_and_not_the_input_codes(self):
        cases = {
            "Withdrawal, of current valid GMP certificate No. IT/1 NCR": "Withdrawal of GMP Certificate",
            "Suspension of the manufacturing authorisation No. 1 in Full": "MIA Suspension / Revocation",
            "Revocation of the marketing authorisation(s) Remove the site.": "Marketing Authorisation Action",
            "Suspension of clinical trials Recommended.": "Suspension of Clinical Trials",
            "Others No action is required.": "Other",
            "Recall of batches already released All. Prohibition of supply All.":
                "Prohibition of Supply; Batch Recall Assessment / Action",
        }  # fmt: skip
        for text, expected in cases.items():
            with self.subTest(text):
                self.assertEqual(self.export_reports(report("1", text))[0]["actionTaken"], expected)

    def test_a_report_that_names_no_product_type_says_so(self):
        scopes = [row["scope"] for row in self.export_reports(report("1"), report("85650"))]
        self.assertEqual(scopes, ["Human Medicinal Products", "Not stated"])

    def test_an_mhra_heading_answered_not_applicable_is_not_an_action(self):
        cases = {
            "Withdrawal of current valid GMP certificates: Not applicable – none held. Marketing authorisation "
            "action : N/a Recall of batches: Not applicable – none released.": "Non-Compliance Statement Issued",
            "Action taken/proposed: suspension In part Withdrawal of current valid GMP certificates: UK MIA 1 "
            "Prohibition of supply: No batches to be supplied.":
                "Prohibition of Supply; Withdrawal of GMP Certificate; MIA Suspension / Revocation",
        }  # fmt: skip
        for text, expected in cases.items():
            with self.subTest(text):
                rows = self.export_reports(report("a", text, id="mhra-a", src=export.MHRA))
                self.assertEqual(rows[0]["actionTaken"], expected)

    def test_stops_on_an_action_heading_it_does_not_know(self):
        for source, text in (
            (export.EMA, "Fine of 10 000 EUR"),
            (export.EMA, "Prohibition of supply All. Restriction, of current valid GMP certificate No. IT/1"),
            (export.EMA, "Prohibition of supply All. Variation of the manufacturing authorisation No. 1"),
            (export.MHRA, "Prohibition of supply: All. Suspension of clinical trials: All."),
        ):
            with self.subTest(text):
                self.inputs[EU_UK] = eu_uk(report("1", text, src=source))
                self.assertStops("unknown action heading")

    def test_an_action_described_under_another_heading_needs_its_quoted_words(self):
        text = "Others Withdrawal of GMP certificates NL/H 24/2051740A and others."
        self.assertEqual(
            self.export_reports(report("188001", text))[0]["actionTaken"], "Withdrawal of GMP Certificate; Other"
        )
        self.inputs[EU_UK] = eu_uk(report("188001", "Others The certificates were restored."))
        self.assertStops("no longer says")

    def test_published_reports_carry_every_action_quoted_in_the_script(self):
        with (ROOT / "data" / "eu-uk-gmp-ncrs.csv").open(encoding="utf-8", newline="") as f:
            published = {row["reportRef"]: row["actionTaken"].split("; ") for row in csv.DictReader(f)}
        for ref in export.STATED_IN_TEXT.keys() & published.keys():
            with self.subTest(ref):
                labels = {export.ACTION_LABELS[action] for action in export.STATED_IN_TEXT[ref]}
                self.assertLessEqual(labels, set(published[ref]))

    def test_stops_when_a_report_is_incomplete(self):
        cases = [(key, " ") for key in ("id", "src", "rn", "ref", "m", "ctry", "auth", "issDt", "inspDt", "actTxt", "srcUrl")]
        cases += [("m", None), ("pt", None), ("d", []), ("pt", ["Human", ""]), ("d", ["pests; dust"])]
        for key, value in cases:
            with self.subTest(key=key, value=value):
                self.inputs[EU_UK] = eu_uk(report("1"), {**report("2"), key: value})
                self.assertStops("missing or|cannot be stored")

    def test_stops_when_reports_are_missing_or_repeated(self):
        self.inputs[EU_UK]["reports"].pop()
        self.assertStops("totalNcrs")
        self.inputs[EU_UK] = eu_uk(report("1"), report("1"))
        self.assertStops("more than once: eu-1-maker")

    def test_publishes_one_name_for_each_authority(self):
        rows = self.export_reports(report("1", auth="Medicines Authority"), report("2", auth="Malta Medicines Authority"))
        self.assertEqual({row["authority"] for row in rows}, {"Malta Medicines Authority"})
        self.assertEqual(self.summary()["uniqueAuthorities"], 1)

    def test_a_finding_about_something_else_is_not_a_sterility_finding(self):
        sterility = ["sterility-assurance-annex-1"]
        rows = self.export_reports(
            report("1", d=sterility, nat="Product without a marketing authorisation."),
            report("2", d=sterility, nat="Sterile filling was not validated."),
        )
        self.assertEqual([row["deficiencies"] for row in rows], ["other", "sterility-assurance-annex-1"])
        self.assertEqual(self.summary()["sterilityOrContaminationCount"], 1)

    def test_summary_is_counted_from_the_exported_rows(self):
        self.export_reports(
            report("1", "Others None."), report("2", issDt="2025-06-30"), report("3", ctry="China", ctrySlug="china")
        )
        summary = self.summary()
        self.assertEqual(summary["prohibitionOfSupplyCount"], 2)
        self.assertEqual({a["label"]: a["count"] for a in summary["byAction"][:2]}, {"Prohibition of Supply": 2, "Other": 1})
        self.assertEqual(summary["byYear"][0], {"year": "2025", "total": 1, "eu": 1, "uk": 0})
        topic = summary["deficiencies"][0]
        self.assertEqual((topic["slug"], topic["ncrCount"], topic["ncrSharePct"]), ("cross-contamination-premises", 3, 100))
        self.assertEqual(topic["topCountries"][0], {"name": "India", "slug": "india", "count": 2})
        self.assertEqual(topic["reportIds"], ["eu-1-maker", "eu-2-maker", "eu-3-maker"])

    # FDA 503B outsourcing facilities

    def test_stops_when_the_503b_register_does_not_add_up(self):
        register = self.inputs[OUTSOURCING]
        for key in ("total", "statesCount"):
            with self.subTest(key):
                register[key] += 1
                self.assertStops(key)
                register[key] -= 1
        register["facilities"][2] = facility("Beta", "TX")
        self.assertStops("more than once: beta-somerset-tx")

    def test_stops_when_the_row_in_the_data_quality_note_changes(self):
        for key, value in (("inspectionAction", "N/A"), ("mostRecentRegistration", "10/20/2027")):
            with self.subTest(key):
                self.inputs[OUTSOURCING]["facilities"][0] = facility("Hyalo Technologies", **{key: value})
                self.assertStops("dataQualityNote")

    # FDA recall causes

    def test_recall_totals_and_causes_come_from_the_same_input(self):
        self.export()
        published = self.summary("openfda-recall-causes-2023-2026.json")
        self.assertEqual([c["total"] for c in published["causes"]], [30, 20])
        self.assertEqual((published["totalUniqueRecalls"], published["totalCategoryMatches"]), (1240, 50))
        for figure in ("1,240", "40 drug", "1,200 device", "The 2 root causes", "up to 50"):
            self.assertIn(figure, published["methodologyNote"])
        rows = self.rows("openfda-recall-causes-2023-2026.csv")
        self.assertEqual([(r["slug"], r["total_recalls"]) for r in rows], [("cgmp-deviations", "30"), ("contamination", "20")])


if __name__ == "__main__":
    unittest.main()
