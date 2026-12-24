"""Tests for scripts/refresh_openfda.py. They use made-up records and never contact openFDA."""

import io
import json
import random
import sys
import tempfile
import unittest
import urllib.error
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))

import refresh_openfda as refresh  # noqa: E402


def reply(results, total=None, edition="2026-12-14"):
    return {"meta": {"last_updated": edition, "results": {"total": total}}, "results": results}


class ApiTest(unittest.TestCase):
    def patch(self, target, name, *new):
        patcher = mock.patch.object(target, name, *new)
        patcher.start()
        self.addCleanup(patcher.stop)

    def setUp(self):
        self.patch(refresh.time, "sleep")

    def answer(self, *replies):
        """Make openFDA return `replies` in order. A number stands for an HTTP error."""
        queue = list(replies)

        def urlopen(request, timeout):
            answer = queue.pop(0)
            if isinstance(answer, int):
                raise urllib.error.HTTPError(request.full_url, answer, "", None, io.BytesIO())
            return io.BytesIO(json.dumps(answer).encode())

        self.patch(refresh.urllib.request, "urlopen", urlopen)

    def test_pages_until_every_record_is_read(self):
        self.answer(reply([{"id": 1, "x": "a"}, {"id": 2}], 3), reply([{"id": 3}], 3))
        rows = refresh.OpenFDA("device/pma").records(("id",), ("id",))
        self.assertEqual(rows, [{"id": 1}, {"id": 2}, {"id": 3}])

    def test_keeps_a_record_fda_lists_twice(self):
        self.answer(reply([{"id": 1}, {"id": 1}], 3), reply([{"id": 2}], 3))
        self.assertEqual(len(refresh.OpenFDA("device/pma").records(("id",), ("id",))), 3)

    def test_stops_when_paging_loses_or_repeats_a_record(self):
        for replies in ([reply([{"id": 1}], 2), reply([], 2)], [reply([{"id": 1}], 2), reply([{"id": 1}], 2)]):
            with self.subTest(replies=replies):
                self.answer(*replies)
                with self.assertRaises(refresh.SourceError):
                    refresh.OpenFDA("device/pma").records(("id",), ("id",))

    def test_stops_when_fda_publishes_a_new_edition_part_way(self):
        self.answer(reply([{"id": 1}], 2), reply([{"id": 2}], 2, edition="2026-12-21"))
        with self.assertRaisesRegex(refresh.SourceError, "2026-12-14 to 2026-12-21"):
            refresh.OpenFDA("device/pma").records(("id",), ("id",))

    def test_a_query_that_matches_nothing_is_an_error(self):
        self.answer(404)
        with self.assertRaisesRegex(refresh.SourceError, "HTTP 404"):
            refresh.OpenFDA("device/event").count("event_type.exact", "x:y", 5)

    def test_retries_a_server_error(self):
        self.answer(500, reply([{"term": "Death", "count": 2}]))
        self.assertEqual(refresh.OpenFDA("device/event").count("event_type.exact", "x:y", 5), [("Death", 2)])


class TextTest(unittest.TestCase):
    def test_clean_repairs_windows_1252_characters_and_spacing(self):
        self.assertEqual(refresh.clean(" Prep Kit \x96  Vaccine\nInjection "), "Prep Kit – Vaccine Injection")
        self.assertEqual(refresh.clean("Göteborg"), "Göteborg")
        self.assertEqual(refresh.clean(None), "")

    def test_ties_are_alphabetical(self):
        self.assertEqual(refresh.ranked(["b", "a", "c", "c"]), [("c", 2), ("a", 1), ("b", 1)])


def device(number, days, panel="Cardiovascular", code="DXN", applicant="Acme", **other):
    received = refresh.date(2025, 1, 1)
    decided = received + refresh.date.resolution * days
    return dict.fromkeys(refresh.K510_FIELDS + refresh.PMA_FIELDS) | {
        "k_number": number,
        "pma_number": number,
        "supplement_number": "",
        "supplement_type": "",
        "date_received": received.isoformat(),
        "decision_date": decided.isoformat(),
        "advisory_committee_description": panel,
        "product_code": code,
        "applicant": applicant,
        **other,
    }


CLASSES = {"DXN": dict.fromkeys(refresh.CLASS_FIELDS, "") | {"device_name": "Cuff"}}


class Device510kTest(unittest.TestCase):
    def test_medians_use_every_record_not_the_newest(self):
        # The newest 100 took 200 days and the older 300 took 100. A median of the newest 100 would say 200.
        records = [device(f"K{i:06}", 200 if i < 100 else 100) for i in range(400)]
        summary = refresh.build_510k(records, {"2023": 1}, CLASSES, "2026-12-14")
        self.assertEqual(summary["overallMedianReviewDays"], 100)
        self.assertEqual(summary["panels"][0]["medianReviewDays"], 100)
        self.assertEqual(summary["panels"][0]["sampledCount"], 400)
        self.assertEqual(summary["productCodes"][0]["medianReviewDays"], 100)

    def test_output_does_not_depend_on_record_order(self):
        records = [device(f"K{i:06}", i % 7, applicant=f"Maker {i % 5}") for i in range(60)]
        shuffled = random.Random(1).sample(records, len(records))
        self.assertEqual(
            refresh.build_510k(records, {}, CLASSES, "2026-12-14"),
            refresh.build_510k(shuffled, {}, CLASSES, "2026-12-14"),
        )

    def test_impossible_review_times_are_left_out_of_the_median(self):
        records = [device("K1", 10), device("K2", 30), device("K3", -5), device("K4", 0, date_received="")]
        self.assertEqual(refresh.median_days(records), 20)


class PmaTest(unittest.TestCase):
    def previous(self):
        tracks = [{"slug": slug, "label": slug, "rawTerm": ""} for slug in refresh.PMA_TRACKS]
        return {"source": "FDA", "supplementTracks": tracks}

    def test_both_180_day_types_count_as_one_track(self):
        types = refresh.PMA_TRACKS["180-day-supplement"]
        records = [device("P1", 100), *(device("P1", 180, supplement_number="S1", supplement_type=t) for t in types)]
        summary, _ = refresh.build_pma(records, 9, self.previous(), "2026-12-14")
        track = next(t for t in summary["supplementTracks"] if t["slug"] == "180-day-supplement")
        self.assertEqual((track["count2024To2026"], track["medianReviewDays"]), (2, 180))
        self.assertEqual(summary["originalPmas2024To2026"], 1)

    def test_stops_on_a_supplement_type_with_no_track(self):
        with self.assertRaisesRegex(refresh.SourceError, "New Track"):
            refresh.build_pma([device("P1", 5, supplement_type="New Track")], 1, self.previous(), "2026-12-14")


def shortage(name="Drug Injection", **other):
    return dict.fromkeys(refresh.SHORTAGE_FIELDS) | {
        "generic_name": name,
        "status": "Current",
        "dosage_form": "Injection",
        "company_name": "Acme",
        "package_ndc": "1-1",
        "initial_posting_date": "01/02/2025",
        "update_date": "03/04/2026",
        **other,
    }


class ShortagesTest(unittest.TestCase):
    def build(self, *records):
        return refresh.build_shortages(list(records), "2026-12-23")["drugs"]

    def test_every_presentation_is_kept(self):
        [drug] = self.build(*(shortage(package_ndc=f"1-{i}", company_name=f"Maker {i}") for i in range(40)))
        self.assertEqual((drug["ndcCount"], len(drug["presentations"]), len(drug["manufacturers"])), (40, 40, 40))

    def test_only_fdas_shortage_reason_is_called_a_reason(self):
        [drug] = self.build(shortage(related_info="Check wholesalers for inventory"))
        self.assertEqual(drug["shortageReasons"], [])
        self.assertNotIn("reason", drug["presentations"][0])
        self.assertEqual(drug["presentations"][0]["relatedInfo"], "Check wholesalers for inventory")

    def test_eye_drops_are_not_injectable(self):
        drops = shortage("Drug Solution", dosage_form="Ophthalmic Solution", openfda={"route": ["OPHTHALMIC"]})
        vial = shortage("Drug Powder", dosage_form="Powder, For Solution", openfda={"route": ["INTRAVENOUS"]})
        self.assertEqual([d["isInjectable"] for d in self.build(drops, vial)], [True, False])

    def test_stops_when_fda_does_not_say_how_a_solution_is_given(self):
        with self.assertRaisesRegex(refresh.SourceError, "no route for 'New Solution'"):
            self.build(shortage("New Solution", dosage_form="Solution"))


class MaudeTest(unittest.TestCase):
    ACCENTED = "NOBEL BIOCARE AB GÖTEBORG"

    def test_spellings_of_one_maker_are_merged(self):
        makers = refresh.merge_spellings(
            [("ACME, INC.", 5), ("Acme Inc", 4), ("OTHER", 8), ("UNKNOWN", 99), ("GÖTEBORG", 2), ("Goteborg", 1)]
        )
        self.assertEqual([(m["name"], m["count"]) for m in makers], [("Acme Inc", 9), ("OTHER", 8), ("Goteborg", 3)])

    def test_every_spelling_is_found_from_the_words_openfda_can_search(self):
        names = [(self.ACCENTED, 5), ("Nobel Biocare AB Göteborg", 4), ("NOBEL BIOCARE AB", 9)]
        api = mock.Mock(**{"count.return_value": names})
        [maker] = refresh.merge_spellings([(self.ACCENTED, 5)])
        maker = refresh.with_all_spellings(api, maker)
        self.assertIn('"NOBEL BIOCARE AB"', api.count.call_args.args[1])
        self.assertEqual((maker["name"], maker["count"]), ("Nobel Biocare AB Göteborg", 9))

    def test_an_accented_maker_is_searched_for_with_a_wildcard(self):
        api = mock.Mock(**{"total.return_value": 427557})
        search = refresh.maker_search(api, {self.ACCENTED: 427557})
        self.assertIn("NOBEL*BIOCARE*AB*G*TEBORG", search)
        self.assertTrue(search.isascii())

    def test_stops_when_a_wildcard_finds_other_makers_too(self):
        api = mock.Mock(**{"total.return_value": 500000})
        with self.assertRaisesRegex(refresh.SourceError, "GÖTEBORG"):
            refresh.maker_search(api, {self.ACCENTED: 427557})

    def test_only_a_negligible_spelling_may_be_left_out(self):
        api = mock.Mock(**{"total.return_value": 9})
        search = refresh.maker_search(api, {"Acme": 10000, "Acme\xa0": 1})
        self.assertTrue(search.endswith('(device.manufacturer_d_name.exact:"Acme")'))

    def test_product_codes_leave_out_placeholders_and_ignore_case(self):
        api = mock.Mock(**{"count.return_value": [("FRN", 9), ("-", 8), ("BRY", 5), ("BRy", 5), ("LLZ", 1)]})
        self.assertEqual(refresh.top_product_codes(api, "x:y", 2), [("BRY", 10), ("FRN", 9)])

    def test_event_types_never_exceed_the_total(self):
        api = mock.Mock(**{"count.return_value": [("Injury", 6), ("Death", 1)], "total.return_value": 5})
        with self.assertRaisesRegex(refresh.SourceError, "more than the total"):
            refresh.event_types(api, "x:y")


class WriteTest(unittest.TestCase):
    def test_a_failure_leaves_every_file_as_it_was(self):
        with tempfile.TemporaryDirectory() as folder:
            first, second = Path(folder, "a.csv"), Path(folder, "missing", "b.csv")
            first.write_text("old")
            with self.assertRaises(OSError):
                refresh.write_all({first: "new", second: "new"})
            self.assertEqual(first.read_text(), "old")
            self.assertEqual([path.name for path in Path(folder).iterdir()], ["a.csv"])


if __name__ == "__main__":
    unittest.main()
