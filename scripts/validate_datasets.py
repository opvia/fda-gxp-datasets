#!/usr/bin/env python3
"""Validate schema, RFC-4180 CSV integrity, URLs, and arithmetic invariants for public datasets."""

from __future__ import annotations

import csv
import json
import re
import sys
from collections import Counter
from pathlib import Path

DATA_DIR = Path(__file__).resolve().parent.parent / "data"
DATE_ISO_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
DATE_US_RE = re.compile(r"^\d{1,2}/\d{1,2}/\d{4}$")
PHONE_RE = re.compile(r"\b\d{3}[-.]\d{3}[-.]\d{4}\b")


def assert_true(cond: bool, msg: str) -> None:
    if not cond:
        raise AssertionError(msg)


def validate_eu_uk_gmp() -> None:
    summary = json.loads((DATA_DIR / "eu-uk-gmp-summary.json").read_text(encoding="utf-8"))
    csv_path = DATA_DIR / "eu-uk-gmp-ncrs.csv"
    raw = csv_path.read_text(encoding="utf-8")
    assert_true("undefined" not in raw.lower(), "eu-uk-gmp-ncrs.csv contains 'undefined'")
    assert_true("[object object]" not in raw.lower(), "eu-uk-gmp-ncrs.csv contains '[object Object]'")

    with csv_path.open("r", encoding="utf-8", newline="") as f:
        reader = csv.DictReader(f)
        fieldnames = reader.fieldnames or []
        expected_cols = [
            "slug",
            "authority",
            "source",
            "reportNumber",
            "reportRef",
            "issueDate",
            "inspectionDate",
            "manufacturer",
            "country",
            "actionTaken",
            "scope",
            "deficiencies",
            "sourceUrl",
            "sealUrl",
        ]
        assert_true(
            fieldnames == expected_cols,
            f"eu-uk-gmp-ncrs.csv header mismatch: {fieldnames} != {expected_cols}",
        )
        rows = list(reader)

    assert_true(
        len(rows) == summary["totalNcrs"],
        f"eu-uk-gmp-ncrs.csv row count {len(rows)} != summary totalNcrs {summary['totalNcrs']}",
    )
    slugs: set[str] = set()
    sources = Counter()
    for idx, row in enumerate(rows, start=2):
        assert_true(None not in row, f"Extra columns at eu-uk-gmp-ncrs.csv line {idx}")
        for col in expected_cols:
            val = (row[col] or "").strip()
            assert_true(bool(val), f"Blank cell '{col}' at eu-uk-gmp-ncrs.csv line {idx}")
        assert_true(row["slug"] not in slugs, f"Duplicate slug {row['slug']}")
        slugs.add(row["slug"])
        sources[row["source"]] += 1
        assert_true(
            DATE_ISO_RE.match(row["issueDate"]) is not None,
            f"Bad issueDate '{row['issueDate']}' at line {idx}",
        )
        assert_true(
            DATE_ISO_RE.match(row["inspectionDate"]) is not None,
            f"Bad inspectionDate '{row['inspectionDate']}' at line {idx}",
        )
        assert_true(
            row["sourceUrl"].startswith("https://www.ema.europa.eu/")
            or row["sourceUrl"].startswith("https://cms.mhra.gov.uk/mhra/gmp/"),
            f"Unexpected sourceUrl '{row['sourceUrl']}' at line {idx}",
        )
        assert_true(
            row["sealUrl"]
            == f"https://seal.run/tools/eu-uk-gmp-inspections/report/{row['slug']}",
            f"Bad sealUrl '{row['sealUrl']}' at line {idx}",
        )

    assert_true(
        sources["EMA EudraGMDP"] == summary["euNcrCount"],
        f"EMA count {sources['EMA EudraGMDP']} != {summary['euNcrCount']}",
    )
    assert_true(
        sources["UK MHRA-GMDP"] == summary["ukMhraNcrCount"],
        f"MHRA count {sources['UK MHRA-GMDP']} != {summary['ukMhraNcrCount']}",
    )
    print(
        f"PASS eu-uk-gmp-ncrs.csv: {len(rows)} rows x {len(expected_cols)} cols "
        f"(0 blank cells, 0 undefined, {sources['EMA EudraGMDP']} EMA + {sources['UK MHRA-GMDP']} UK MHRA)"
    )


def validate_fda_503b() -> None:
    json_path = DATA_DIR / "fda-503b-outsourcing-facilities.json"
    csv_path = DATA_DIR / "fda-503b-outsourcing-facilities.csv"
    raw_csv = csv_path.read_text(encoding="utf-8")
    assert_true("undefined" not in raw_csv.lower(), "fda-503b CSV contains 'undefined'")
    assert_true(PHONE_RE.search(raw_csv) is None, "fda-503b CSV leaked phone PII")

    jdata = json.loads(json_path.read_text(encoding="utf-8"))
    with csv_path.open("r", encoding="utf-8", newline="") as f:
        reader = csv.DictReader(f)
        expected_cols = [
            "facility_name",
            "city",
            "state_code",
            "state_name",
            "initial_registration",
            "most_recent_registration",
            "last_inspection",
            "form_483_issued",
            "recall_conducted",
            "inspection_action",
            "sterile_from_bulk",
            "seal_profile_url",
        ]
        assert_true(
            reader.fieldnames == expected_cols,
            f"fda-503b CSV header mismatch: {reader.fieldnames}",
        )
        rows = list(reader)

    assert_true(
        len(rows) == jdata["total"] == len(jdata["facilities"]) and len(rows) >= 50,
        "503B row counts disagree or fall below the source parser minimum",
    )
    locations = {r["state_code"] for r in rows if r["state_code"]}
    assert_true(len(locations) == jdata["statesCount"], "503B location count mismatch")
    assert_true(DATE_ISO_RE.fullmatch(jdata["downloaded"]) is not None, "Missing 503B source date")
    json_keys = [
        "name", "city", "stateCode", "stateName", "initialRegistration", "mostRecentRegistration",
        "lastInspection", "form483Issued", "recallConducted", "inspectionAction", "sterileFromBulk",
        "sealProfileUrl",
    ]

    inspected = 0
    uninspected = 0
    sterile_counts = Counter()
    form483_counts = Counter()
    urls: set[str] = set()

    for idx, (row, jrow) in enumerate(zip(rows, jdata["facilities"]), start=2):
        assert_true(None not in row, f"Extra columns at fda-503b CSV line {idx}")
        assert_true(set(jrow) == set(json_keys), f"Unexpected 503B JSON fields at line {idx}")
        for column, key in zip(expected_cols, json_keys, strict=True):
            assert_true(row[column] == jrow[key], f"CSV/JSON {column} mismatch at line {idx}")

        assert_true(DATE_US_RE.match(row["initial_registration"]) is not None, f"Bad initial_registration at line {idx}")
        assert_true(DATE_US_RE.match(row["most_recent_registration"]) is not None, f"Bad most_recent_registration at line {idx}")

        if row["last_inspection"] == "Not yet inspected":
            uninspected += 1
            assert_true(row["form_483_issued"] == "N/A", f"Uninspected row has form483 at line {idx}")
            assert_true(row["recall_conducted"] == "N/A", f"Uninspected row has recall at line {idx}")
            assert_true(row["inspection_action"] == "N/A", f"Uninspected row has action at line {idx}")
        else:
            assert_true(
                DATE_US_RE.match(row["last_inspection"]) is not None,
                f"Non-canonical last_inspection '{row['last_inspection']}' at line {idx}",
            )
            inspected += 1
            if row["form_483_issued"] == "Yes":
                assert_true(
                    row["inspection_action"] not in ("", "N/A"),
                    f"Inspected 483 row missing inspection_action at line {idx}",
                )

        assert_true(
            row["form_483_issued"] in ("Yes", "No", "N/A"),
            f"Bad form_483_issued '{row['form_483_issued']}' at line {idx}",
        )
        assert_true(
            row["recall_conducted"] in ("Yes", "No", "N/A"),
            f"Bad recall_conducted '{row['recall_conducted']}' at line {idx}",
        )
        assert_true(
            row["sterile_from_bulk"] in ("Yes", "No"),
            f"Bad sterile_from_bulk '{row['sterile_from_bulk']}' at line {idx} (possible column shift)",
        )
        assert_true(
            row["seal_profile_url"].startswith("https://seal.run/tools/fda-503b-directory/facility/"),
            f"Bad seal_profile_url '{row['seal_profile_url']}' at line {idx}",
        )
        assert_true(row["seal_profile_url"] not in urls, f"Duplicate URL at line {idx}")
        urls.add(row["seal_profile_url"])
        sterile_counts[row["sterile_from_bulk"]] += 1
        form483_counts[row["form_483_issued"]] += 1

    assert_true(inspected + uninspected == len(rows), "inspected + uninspected != total")
    print(
        f"PASS fda-503b-outsourcing-facilities.csv & .json: {len(rows)} rows "
        f"(inspected={inspected} + uninspected={uninspected} = {inspected + uninspected}; "
        f"sterile_from_bulk={dict(sterile_counts)}; form_483={dict(form483_counts)})"
    )


def validate_openfda_recalls() -> None:
    jdata = json.loads((DATA_DIR / "openfda-recall-causes-2023-2026.json").read_text(encoding="utf-8"))
    with (DATA_DIR / "openfda-recall-causes-2023-2026.csv").open("r", encoding="utf-8", newline="") as f:
        rows = list(csv.DictReader(f))
    assert_true(len(rows) == len(jdata["causes"]) == 16, "Recall cause row count != 16")
    totals = jdata["totals"]
    drug_tot = sum(v["total"] for v in totals["Drugs"].values())
    dev_tot = sum(v["total"] for v in totals["Devices"].values())
    assert_true(drug_tot + dev_tot == jdata["totalUniqueRecalls"] == 15036, "Recall unique total != 15036")
    for area, yrs in totals.items():
        for yr, v in yrs.items():
            assert_true(v["classI"] + v["classII"] + v["classIII"] == v["total"], f"Recall total mismatch {area} {yr}")
    for row in rows:
        c1, c2, c3, tot = int(row["class_i"]), int(row["class_ii"]), int(row["class_iii"]), int(row["total_recalls"])
        assert_true(c1 + c2 + c3 == tot, f"Recall cause class mismatch {row['slug']}")
    print(
        f"PASS openfda-recall-causes-2023-2026.csv & .json: {jdata['totalUniqueRecalls']:,} unique recalls "
        f"({drug_tot:,} Drugs + {dev_tot:,} Devices), {len(rows)} non-exclusive root-cause categories "
        f"({jdata['totalCategoryMatches']:,} category matches)"
    )


def main() -> None:
    validate_eu_uk_gmp()
    validate_fda_503b()
    validate_openfda_recalls()


if __name__ == "__main__":
    try:
        main()
    except AssertionError as exc:
        print(f"FAIL: {exc}", file=sys.stderr)
        sys.exit(1)
