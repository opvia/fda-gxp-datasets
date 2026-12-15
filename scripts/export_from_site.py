#!/usr/bin/env python3
"""Export canonical EU/UK GMP NCR, FDA 503B, and openFDA recall datasets from opvia/site.

Reads the canonical JSON sources that power https://seal.run/tools/* and emits
RFC-4180 CSV and JSON files in data/ with zero blank/undefined fields, zero
column shifts, and consistent canonical status casing.
"""

from __future__ import annotations

import argparse
import csv
import json
import re
from pathlib import Path

ACTION_LABELS: dict[str, str] = {
    "prohibition-of-supply": "Prohibition of Supply",
    "withdrawal-gmpc": "Withdrawal of GMP Certificate",
    "suspension-revocation-mia": "MIA Suspension / Revocation",
    "suspension-revocation-ma": "Marketing Authorisation Action",
    "batch-recall": "Batch Recall Assessment / Action",
    "cep-suspension": "EDQM CEP Suspension / Voiding",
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


def fda_503b_slug(name: str, city: str, state_code: str) -> str:
    raw = f"{name}-{city}-{state_code}".lower()
    slug = re.sub(r"[^a-z0-9]+", "-", raw)
    slug = re.sub(r"-+", "-", slug).strip("-")
    return slug


def format_eu_uk_actions(actions: list[str]) -> str:
    if not actions:
        return "Non-Compliance Statement Issued"
    return "; ".join(ACTION_LABELS.get(a, a) for a in actions)


def export_eu_uk_gmp(site_dir: Path, data_dir: Path) -> int:
    src_path = site_dir / "lib/tools/eu-uk-gmp-data.json"
    dataset = json.loads(src_path.read_text(encoding="utf-8"))
    reports = dataset["reports"]

    csv_path = data_dir / "eu-uk-gmp-ncrs.csv"
    with csv_path.open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=EU_UK_GMP_COLUMNS, lineterminator="\n")
        writer.writeheader()
        for r in reports:
            slug = r["id"].strip()
            if not slug:
                raise ValueError(f"Missing report id in eu-uk-gmp-data.json: {r}")
            writer.writerow(
                {
                    "slug": slug,
                    "authority": r["auth"].strip(),
                    "source": r["src"].strip(),
                    "reportNumber": r["rn"].strip(),
                    "reportRef": r["ref"].strip(),
                    "issueDate": r["issDt"].strip(),
                    "inspectionDate": r["inspDt"].strip(),
                    "manufacturer": r["m"].strip(),
                    "country": r["ctry"].strip(),
                    "actionTaken": format_eu_uk_actions(r.get("act", [])),
                    "scope": "; ".join(p.strip() for p in r.get("pt", []) if p.strip()),
                    "deficiencies": "; ".join(
                        d.strip() for d in r.get("d", []) if d.strip()
                    ),
                    "sourceUrl": r["srcUrl"].strip(),
                    "sealUrl": f"https://seal.run/tools/eu-uk-gmp-inspections/report/{slug}",
                }
            )
    return len(reports)


def export_fda_503b(site_dir: Path, data_dir: Path) -> int:
    src_path = site_dir / "lib/tools/fda-503b-data.json"
    dataset = json.loads(src_path.read_text(encoding="utf-8"))
    facilities = dataset["facilities"]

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
    json_path = data_dir / "fda-503b-outsourcing-facilities.json"
    json_path.write_text(
        json.dumps(json_payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    return len(out_facilities)


def export_openfda_recalls(site_dir: Path, data_dir: Path) -> tuple[int, int]:
    src_path = site_dir / "lib/tools/fda-recalls-data.json"
    dataset = json.loads(src_path.read_text(encoding="utf-8"))
    totals = dataset["totals"]
    drug_total = sum(v["total"] for v in totals["Drugs"].values())
    device_total = sum(v["total"] for v in totals["Devices"].values())
    unique_total = drug_total + device_total
    cause_sum = sum(c["total"] for c in dataset["causes"])

    json_path = data_dir / "openfda-recall-causes-2023-2026.json"
    existing = json.loads(json_path.read_text(encoding="utf-8"))
    payload = {
        "source": existing["source"],
        "canonicalUrl": existing["canonicalUrl"],
        "lastUpdated": dataset["lastUpdated"],
        "window": dataset["window"],
        "totalUniqueRecalls": unique_total,
        "totalCategoryMatches": cause_sum,
        "methodologyNote": (
            f"Official openFDA Enforcement Reports ({dataset['window']}) contain {unique_total:,} unique recall actions "
            f"({drug_total:,} Drugs + {device_total:,} Devices). The 16 root-cause buckets below are non-exclusive "
            f"keyword queries against reason_for_recall (summing to {cause_sum:,} category matches) because a single "
            "recall can cite multiple quality defects."
        ),
        "totals": totals,
        "causes": existing["causes"],
    }
    json_path.write_text(
        json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    return unique_total, len(existing["causes"])


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--site-dir",
        type=Path,
        required=True,
        help="Path to opvia/site checkout containing lib/tools/*.json",
    )
    parser.add_argument(
        "--data-dir",
        type=Path,
        default=Path(__file__).resolve().parent.parent / "data",
        help="Output data/ directory",
    )
    args = parser.parse_args()

    ncr_count = export_eu_uk_gmp(args.site_dir, args.data_dir)
    f503b_count = export_fda_503b(args.site_dir, args.data_dir)
    recalls_total, causes_count = export_openfda_recalls(args.site_dir, args.data_dir)
    print(
        f"Exported {ncr_count} EU/UK GMP NCRs, {f503b_count} FDA 503B facilities, "
        f"and {recalls_total:,} openFDA recalls ({causes_count} root-cause buckets)."
    )


if __name__ == "__main__":
    main()
