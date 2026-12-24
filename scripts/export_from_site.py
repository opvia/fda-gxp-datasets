#!/usr/bin/env python3
"""Rebuild the EU/UK GMP, FDA 503B and recall-cause files in data/.

Only Seal maintainers can run this, because the three input files are not public. To check a
published file, compare it with the official source that it names. Everything is checked and
written to a temporary folder first, so an export that stops leaves data/ as it was.

Reads the canonical JSON sources that power https://seal.run/tools/* and emits
RFC-4180 CSV and JSON files in data/ with zero blank/undefined fields, zero
column shifts, and consistent canonical status casing.
"""

from __future__ import annotations

import argparse
import csv
import json
import os
import re
import tempfile
from collections import Counter
from pathlib import Path

# The only files this script replaces. Other scripts build the rest of data/.
OUTPUTS = (
    "eu-uk-gmp-ncrs.csv",
    "eu-uk-gmp-summary.json",
    "fda-503b-outsourcing-facilities.csv",
    "fda-503b-outsourcing-facilities.json",
    "openfda-recall-causes-2023-2026.csv",
    "openfda-recall-causes-2023-2026.json",
)

EMA = "EMA EudraGMDP"
MHRA = "UK MHRA-GMDP"

ACTION_LABELS: dict[str, str] = {
    "prohibition-of-supply": "Prohibition of Supply",
    "withdrawal-gmpc": "Withdrawal of GMP Certificate",
    "suspension-revocation-mia": "MIA Suspension / Revocation",
    "suspension-revocation-ma": "Marketing Authorisation Action",
    "batch-recall": "Batch Recall Assessment / Action",
    "cep-suspension": "EDQM CEP Suspension / Voiding",
    "suspension-clinical-trials": "Suspension of Clinical Trials",
    "other": "Other",
}

# The headings that the two registers print above the actions in a report. They are matched exactly,
# because "Revocation" alone could be a manufacturing licence or a marketing authorisation.
EMA_HEADINGS: dict[str, str | None] = {
    "Suspension of the manufacturing authorisation No.": "suspension-revocation-mia",
    "Revocation of the manufacturing authorisation No.": "suspension-revocation-mia",
    "Suspension of the marketing authorisation(s)": "suspension-revocation-ma",
    "Revocation of the marketing authorisation(s)": "suspension-revocation-ma",
    "Requested Variation of the marketing authorisation(s)": "suspension-revocation-ma",
    "Withdrawal, of current valid GMP certificate No.": "withdrawal-gmpc",
    "Restriction of current valid GMP certificate No.": None,
    "Recall of batches already released": "batch-recall",
    "Prohibition of supply": "prohibition-of-supply",
    "Suspension or voiding of CEP (action to be taken by EDQM)": "cep-suspension",
    "Suspension of clinical trials": "suspension-clinical-trials",
    "Others": "other",
}
MHRA_HEADINGS: dict[str, str | None] = {
    "Action taken/proposed": "suspension-revocation-mia",
    "Marketing authorisation value": "suspension-revocation-ma",
    "Marketing authorisation action": "suspension-revocation-ma",
    "Withdrawal of current valid GMP certificates": "withdrawal-gmpc",
    "Withdrawal of previous GMP Certificate No": "withdrawal-gmpc",
    "Recall of batches": "batch-recall",
    "Prohibition of supply": "prohibition-of-supply",
    "Additional comments": None,
}

# Actions that an EudraGMDP report describes under a different heading, by report reference. Each
# was read in the report. The export stops if the words quoted here are no longer in it.
STATED_IN_TEXT: dict[str, dict[str, str]] = {
    "188001": {"withdrawal-gmpc": "Withdrawal of GMP certificates NL/H 24/2051740A"},
    "187807": {
        "suspension-revocation-mia": "Action on the Manufacturing Authorisation: Temporary suspension",
        "suspension-revocation-ma": "should not be authorised in any new/ongoing marketing authorisation",
    },
    "187173": {"suspension-revocation-ma": "not initiating or authorising new marketing authorisations"},
    "186598": {
        "suspension-revocation-mia": "Suspension of the manufacturing authorization No. aM-194/2024",
        "batch-recall": "to recommend the recall of batches already manufactured",
    },
    "185010": {"suspension-revocation-ma": "not initiating or authorising new marketing authorisations"},
    "184851": {"suspension-revocation-ma": "not initiating or authorising new marketing authorisations"},
    "184031": {"batch-recall": "in order to proceed with their recall"},
    "180434": {"suspension-revocation-ma": "should not be authorised in any new/ongoing marketing authorisation"},
    "180435": {"suspension-revocation-ma": "should not be authorised in any new/ongoing marketing authorisation"},
    "180341": {"suspension-revocation-ma": "no marketing authorisation applications, line extensions"},
    "177533": {"suspension-revocation-ma": "refraining from initiating or authorizing marketing authorization"},
    "173560": {"withdrawal-gmpc": "Withdrawal of MT/032HM/2022"},
    "172256": {"suspension-revocation-mia": "Revocation of Manufacturing Authorisation No. 011/0233/15"},
    "172257": {"suspension-revocation-mia": "Revocation of Manufacturing Authorisation No. 011/0233/15"},
    "172258": {"suspension-revocation-mia": "Revocation of Manufacturing Authorisation No. 011/0233/15"},
    "170625": {"suspension-revocation-ma": "Actions on Marketing Authorisations should be assessed"},
    "169602": {"suspension-revocation-ma": "refusal to grant * of Marketing Authorisation(s)"},
    "167786": {"suspension-revocation-ma": "Refusal of the national marketing authorization request"},
    "166971": {"withdrawal-gmpc": "GMP Certificate number MT/026HM/2019 will be withdrawn"},
    "163487": {"suspension-revocation-ma": "No new marketing authorisation applications, line extensions"},
    "156891": {"suspension-revocation-ma": "No marketing authorisation applications, line extensions"},
    "129602": {"batch-recall": "No recall is necessary"},
}

# These two EudraGMDP reports name no product type, so the one in the input has no source.
NO_SCOPE_STATED = {"129602", "85650"}

# The registers print these authorities under two names. Publish one, so that reports group correctly.
AUTHORITY_NAMES: dict[str, str] = {
    "Federal Agency for Medicines and Health Products": "Federal Agency For Medicines And Health Products",
    "French National Agency for Medicines and Health Products Safety": "National Agency For The Safety Of Medicine And Health Products",
    "Medicines Authority": "Malta Medicines Authority",
    "Medicines and Healthcare Products Regulatory Agency": "Medicines and Healthcare products Regulatory Agency (MHRA)",
    "State Institute For Drug Control": "State Institute for Drug Control",
    "Swissmedic Swiss Agency for Therapeutic Products": "Swissmedic, Swiss Agency for Therapeutic Products",
}

RECALL_CAUSE_COLUMNS = {
    "slug": "slug",
    "root_cause": "name",
    "area": "area",
    "total_recalls": "total",
    "class_i": "classI",
    "class_ii": "classII",
    "class_iii": "classIII",
    "linked_cfr_slug": "linkedCfrSlug",
    "seal_explorer_url": "sealExplorerUrl",
}

EU_UK_GMP_COLUMNS = [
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

FDA_503B_COLUMNS = [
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


def read_source(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def write_csv(path: Path, columns: list[str], rows: list[dict]) -> None:
    with path.open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=columns, lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def write_json(path: Path, payload: dict) -> None:
    with path.open("w", encoding="utf-8", newline="\n") as f:
        f.write(json.dumps(payload, indent=2, ensure_ascii=False) + "\n")


def require_count(what: str, stated: int, counted: int) -> None:
    if stated != counted:
        raise ValueError(f"{what}: the source says {stated}, but its records give {counted}")


def require_unique(ids: list[str], what: str) -> None:
    repeated = [item for item, count in Counter(ids).items() if count > 1]
    if repeated:
        raise ValueError(f"{what} listed more than once: {', '.join(repeated)}")


def fda_503b_slug(name: str, city: str, state_code: str) -> str:
    raw = f"{name}-{city}-{state_code}".lower()
    slug = re.sub(r"[^a-z0-9]+", "-", raw)
    slug = re.sub(r"-+", "-", slug).strip("-")
    return slug


def required_text(record: dict, key: str) -> str:
    value = record.get(key)
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{record.get('id') or record}: {key} is missing or blank")
    return value.strip()


def required_list(record: dict, key: str) -> list[str]:
    """A list that will share one cell, so no item may be blank or contain the separator."""
    items = record.get(key)
    if not isinstance(items, list) or not items:
        raise ValueError(f"{record.get('id')}: {key} is missing or empty")
    if any(not isinstance(item, str) or not item.strip() or ";" in item for item in items):
        raise ValueError(f"{record.get('id')}: {key} has an item that cannot be stored: {items}")
    return [item.strip() for item in items]


def recorded_actions(report: dict) -> str:
    """The actions in a report, read from the regulator's text rather than the input's codes."""
    slug, ref, words = report["id"], required_text(report, "ref"), required_text(report, "actTxt")
    if required_text(report, "src") == MHRA:
        # MHRA prints "Heading: answer", and "Not applicable" where it took no such action.
        found = {
            action
            for heading, action in MHRA_HEADINGS.items()
            if re.search(re.escape(heading) + r" ?: (?!(?i:not applicable|n/a\b))", words)
        }
        known = "|".join(map(re.escape, MHRA_HEADINGS))
        unknown = re.search(r"\w ?: ", re.sub(f"(?:{known}) ?: ", "", words)) is not None
    else:
        found = {
            action
            for heading, action in EMA_HEADINGS.items()
            if re.search(rf"(?:^|\s){re.escape(heading)}(?:\s|$)", words)
        }
        unknown = not words.startswith(tuple(EMA_HEADINGS)) or any(
            words.count(ending) != sum(words.count(h) for h in EMA_HEADINGS if h.endswith(ending))
            for ending in (
                "current valid GMP certificate No.",
                "of the manufacturing authorisation No.",
                "of the marketing authorisation(s)",
            )
        )
    if unknown:
        raise ValueError(f"{slug}: unknown action heading. Read the report and add it: {words[:200]}")
    for action, quote in STATED_IN_TEXT.get(ref, {}).items():
        if quote not in words:
            raise ValueError(f"{slug}: the report no longer says {quote!r}. Read it again.")
        found.add(action)
    labels = [label for action, label in ACTION_LABELS.items() if action in found]
    return "; ".join(labels) or "Non-Compliance Statement Issued"


def finding_topics(report: dict) -> list[str]:
    topics = required_list(report, "d")
    # A finding that fits none of the topics can arrive tagged as sterility, even if its text never
    # mentions it.
    if topics == ["sterility-assurance-annex-1"] and not re.search("steril|asep", required_text(report, "nat"), re.I):
        return ["other"]
    return topics


def export_eu_uk_gmp(source_dir: Path, out_dir: Path) -> int:
    dataset = read_source(source_dir / "eu-uk-gmp-data.json")
    rows = []
    for r in dataset["reports"]:
        slug = required_text(r, "id")
        authority = required_text(r, "auth")
        rows.append(
            {
                "slug": slug,
                "authority": AUTHORITY_NAMES.get(authority, authority),
                "source": required_text(r, "src"),
                "reportNumber": required_text(r, "rn"),
                "reportRef": required_text(r, "ref"),
                "issueDate": required_text(r, "issDt"),
                "inspectionDate": required_text(r, "inspDt"),
                "manufacturer": required_text(r, "m"),
                "country": required_text(r, "ctry"),
                "actionTaken": recorded_actions(r),
                "scope": "Not stated" if r["ref"] in NO_SCOPE_STATED else "; ".join(required_list(r, "pt")),
                "deficiencies": "; ".join(finding_topics(r)),
                "sourceUrl": required_text(r, "srcUrl"),
                "sealUrl": f"https://seal.run/tools/eu-uk-gmp-inspections/report/{slug}",
            }
        )
    summary = eu_uk_gmp_summary(dataset, rows)
    require_unique([row["slug"] for row in rows], "EU/UK report")
    for key in ("totalNcrs", "euNcrCount", "ukMhraNcrCount"):
        require_count(f"EU/UK {key}", dataset[key], summary[key])
    write_csv(out_dir / "eu-uk-gmp-ncrs.csv", EU_UK_GMP_COLUMNS, rows)
    write_json(out_dir / "eu-uk-gmp-summary.json", summary)
    return len(rows)


def eu_uk_gmp_summary(dataset: dict, rows: list[dict]) -> dict:
    """The totals published beside the CSV, counted from its rows so that the two always agree."""

    def having(column: str, *values: str) -> list[dict]:
        return [row for row in rows if set(values) & set(row[column].split("; "))]

    def by_register(chosen: list[dict]) -> tuple[int, int]:
        eu = sum(row["source"] == EMA for row in chosen)
        return eu, len(chosen) - eu

    by_year = []
    for year in sorted({row["issueDate"][:4] for row in rows}):
        in_year = [row for row in rows if row["issueDate"].startswith(year)]
        eu, uk = by_register(in_year)
        by_year.append({"year": year, "total": len(in_year), "eu": eu, "uk": uk})

    country_slugs = {report["ctry"]: report["ctrySlug"] for report in dataset["reports"]}
    topics = []
    for topic in dataset["deficiencies"]:
        tagged = having("deficiencies", topic["slug"])
        eu, uk = by_register(tagged)
        topics.append(
            {
                **topic,
                "ncrCount": len(tagged),
                "ncrSharePct": int(100 * len(tagged) / len(rows) + 0.5),
                "euNcrCount": eu,
                "ukNcrCount": uk,
                "topCountries": [
                    {"name": name, "slug": country_slugs[name], "count": count}
                    for name, count in Counter(row["country"] for row in tagged).most_common(8)
                ],
                "reportIds": [row["slug"] for row in tagged],
            }
        )
    by_action = [
        {"slug": action, "label": label, "count": len(having("actionTaken", label))}
        for action, label in ACTION_LABELS.items()
    ]
    eu, uk = by_register(rows)
    return {
        **{key: dataset[key] for key in ("lastUpdated", "eudraSource", "eudraSourceUrl", "mhraSource", "mhraSourceUrl")},
        "interactiveExplorer": "https://seal.run/tools/eu-uk-gmp-inspections",
        "apiEndpoint": "https://seal.run/api/eu-uk-gmp",
        "mcpTool": "search_eu_uk_gmp_inspections",
        "totalNcrs": len(rows),
        "euNcrCount": eu,
        "ukMhraNcrCount": uk,
        "prohibitionOfSupplyCount": len(having("actionTaken", "Prohibition of Supply")),
        "sterilityOrContaminationCount": len(
            having("deficiencies", "sterility-assurance-annex-1", "cross-contamination-premises")
        ),
        "dataIntegrityOrPqsCount": len(
            having("deficiencies", "pharmaceutical-quality-system", "documentation-data-integrity")
        ),
        "uniqueManufacturers": len({row["manufacturer"].lower() for row in rows}),
        "uniqueCountries": len({row["country"] for row in rows}),
        "uniqueAuthorities": len({row["authority"] for row in rows}),
        "byYear": by_year,
        "byAction": sorted(by_action, key=lambda action: -action["count"]),
        "deficiencies": sorted(topics, key=lambda topic: -topic["ncrCount"]),
        "mhraRegister": dataset["mhraRegister"],
    }


def export_fda_503b(source_dir: Path, data_dir: Path) -> int:
    dataset = read_source(source_dir / "fda-503b-data.json")
    facilities = dataset["facilities"]
    require_count("503B total", dataset["total"], len(facilities))
    require_count("503B statesCount", dataset["statesCount"], len({f["stateCode"] for f in facilities} - {""}))
    require_unique([fda_503b_slug(f["name"], f["city"], f["stateCode"]) for f in facilities], "503B page")
    # dataQualityNote below describes one repaired row. Stop when that row changes, or the note
    # would go on describing a repair that is no longer in the data.
    repaired = ["10/21/2026", "Open", "Yes"]
    fields = ("mostRecentRegistration", "inspectionAction", "sterileFromBulk")
    if repaired not in [[f[key] for key in fields] for f in facilities if f["name"].startswith("Hyalo")]:
        raise ValueError("503B: the Hyalo Technologies row has changed, so rewrite dataQualityNote")

    out_facilities = []
    csv_path = data_dir / "fda-503b-outsourcing-facilities.csv"
    with csv_path.open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=FDA_503B_COLUMNS, lineterminator="\n")
        writer.writeheader()
        for fac in facilities:
            slug = fda_503b_slug(fac["name"], fac["city"], fac["stateCode"])
            profile_url = f"https://seal.run/tools/fda-503b-directory/facility/{slug}"
            writer.writerow(
                {
                    "facility_name": fac["name"],
                    "city": fac["city"],
                    "state_code": fac["stateCode"],
                    "state_name": fac["stateName"],
                    "initial_registration": fac["initialRegistration"],
                    "most_recent_registration": fac["mostRecentRegistration"],
                    "last_inspection": fac["lastInspection"],
                    "form_483_issued": fac["form483Issued"],
                    "recall_conducted": fac["recallConducted"],
                    "inspection_action": fac["inspectionAction"],
                    "sterile_from_bulk": fac["sterileFromBulk"],
                    "seal_profile_url": profile_url,
                }
            )
            out_facilities.append({**fac, "sealProfileUrl": profile_url})

    json_payload = {
        "source": dataset["source"],
        "sourceUrl": dataset["sourceUrl"],
        "canonicalUrl": "https://seal.run/tools/fda-503b-directory",
        "downloaded": dataset["downloaded"],
        "total": dataset["total"],
        "statesCount": dataset["statesCount"],
        "privacyNote": "Corporate registration records only; individual personal contacts and telephone numbers are omitted.",
        "dataQualityNote": "Normalized FDA source capitalization ('Not yet Inspected' -> 'Not yet inspected' on Empower Clinic Services New Jersey) and repaired FDA's 11/20/2026 HTML table column shift on Hyalo Technologies Limited Liability Company (inspectionAction='Open', sterileFromBulk='Yes' restored from FDA's 18 Nov 2026 snapshot for the same 10/21/2026 registration).",
        "facilities": out_facilities,
    }
    write_json(data_dir / "fda-503b-outsourcing-facilities.json", json_payload)
    return len(out_facilities)


def export_openfda_recalls(source_dir: Path, out_dir: Path) -> tuple[int, int]:
    dataset = read_source(source_dir / "fda-recalls-data.json")
    totals = dataset["totals"]
    drug_total = sum(v["total"] for v in totals["Drugs"].values())
    device_total = sum(v["total"] for v in totals["Devices"].values())
    record_total = drug_total + device_total
    causes = [
        {
            **{key: cause[key] for key in ("slug", "name", "area", "total", "classI", "classII", "classIII")},
            "linkedCfrSlug": cause["cfrSlug"],
            "sealExplorerUrl": f"https://seal.run/tools/fda-recall-explorer/{cause['slug']}",
        }
        for cause in dataset["causes"]
    ]
    require_unique([cause["slug"] for cause in causes], "Recall cause")
    match_total = sum(cause["total"] for cause in causes)
    payload = {
        "source": "openFDA Drug & Device Enforcement Reports via Seal",
        "canonicalUrl": "https://seal.run/tools/fda-recall-explorer",
        "lastUpdated": dataset["lastUpdated"],
        "window": dataset["window"],
        "totalUniqueRecalls": record_total,
        "totalCategoryMatches": match_total,
        "methodologyNote": (
            f"openFDA's enforcement reports for {dataset['window']} hold {record_total:,} classified recall records "
            f"({drug_total:,} drug and {device_total:,} device). FDA numbers each recalled product separately, so one "
            f"recall can have several records. The {len(causes)} root causes below are keyword searches of "
            f"reason_for_recall. A record can match more than one, so they add up to {match_total:,}."
        ),
        "totals": totals,
        "causes": causes,
    }
    rows = [{column: cause[key] for column, key in RECALL_CAUSE_COLUMNS.items()} for cause in causes]
    write_csv(out_dir / "openfda-recall-causes-2023-2026.csv", list(RECALL_CAUSE_COLUMNS), rows)
    write_json(out_dir / "openfda-recall-causes-2023-2026.json", payload)
    return record_total, len(causes)


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--source-dir",
        type=Path,
        required=True,
        help="Folder holding eu-uk-gmp-data.json, fda-503b-data.json and fda-recalls-data.json",
    )
    parser.add_argument(
        "--data-dir",
        type=Path,
        default=Path(__file__).resolve().parent.parent / "data",
        help="Output data/ directory",
    )
    args = parser.parse_args(argv)

    with tempfile.TemporaryDirectory(prefix=".export-", dir=args.data_dir) as folder:
        staged = Path(folder)
        ncr_count = export_eu_uk_gmp(args.source_dir, staged)
        f503b_count = export_fda_503b(args.source_dir, staged)
        recalls_total, causes_count = export_openfda_recalls(args.source_dir, staged)
        written = sorted(path.name for path in staged.iterdir())
        if written != sorted(OUTPUTS):
            raise RuntimeError(f"Expected to write {sorted(OUTPUTS)}, but wrote {written}")
        for name in OUTPUTS:
            os.replace(staged / name, args.data_dir / name)
    print(
        f"Exported {ncr_count} EU/UK GMP NCRs, {f503b_count} FDA 503B facilities, "
        f"and {recalls_total:,} openFDA recall records ({causes_count} root causes)."
    )


if __name__ == "__main__":
    main()
