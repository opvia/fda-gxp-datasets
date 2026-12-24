#!/usr/bin/env python3
"""Rebuild the 510(k), PMA, drug shortage and MAUDE files in data/ from FDA's public API.

    python3 scripts/refresh_openfda.py 510k pma shortages maude

Needs Python 3.9 or later and an internet connection. It uses no third-party packages, API key or
private input. openFDA allows 1,000 requests a day without a key: maude makes about 310, the others
fewer than 20 each.

Each dataset comes from one openFDA edition, whose date is saved as `lastUpdated`. If a request fails,
a query unexpectedly matches nothing, or FDA publishes a new edition part-way through, the script stops
and leaves that dataset's files as they were.
"""

from __future__ import annotations

import argparse
import csv
import io
import json
import math
import os
import re
import statistics
import time
import unicodedata
import urllib.error
import urllib.parse
import urllib.request
from collections import Counter, defaultdict
from datetime import date
from pathlib import Path

DATA_DIR = Path(__file__).resolve().parent.parent / "data"
SITE = "https://seal.run/tools"
PAGE_SIZE = 1000
KEYLESS_COUNT_LIMIT = 100  # openFDA refuses longer counts without an API key


class SourceError(RuntimeError):
    """openFDA did not return what this script needs, so nothing may be written."""


class OpenFDA:
    """Requests to one openFDA endpoint, all of which must come from the same edition."""

    def __init__(self, endpoint: str) -> None:
        self.endpoint = endpoint
        self.edition = ""

    def get(self, **params: object) -> dict:
        query = "&".join(
            f"{key}={urllib.parse.quote_plus(str(value), safe=':[]()')}" for key, value in params.items()
        )
        url = f"https://api.fda.gov/{self.endpoint}.json?{query}"
        request = urllib.request.Request(url, headers={"User-Agent": "fda-gxp-datasets/1.0"})
        for attempt in range(5):
            try:
                with urllib.request.urlopen(request, timeout=90) as response:
                    body = json.load(response)
                break
            except urllib.error.HTTPError as error:
                error.close()
                # 404 means "no matches". Every query here must match something, so it is an error too.
                if error.code != 429 and error.code < 500:
                    raise SourceError(f"HTTP {error.code} for {url}") from error
                failure = error
            except (urllib.error.URLError, TimeoutError) as error:
                failure = error
            time.sleep(3 * 2**attempt)
        else:
            raise SourceError(f"gave up on {url}: {failure}")
        time.sleep(0.3)  # openFDA allows 240 requests a minute
        edition = body["meta"]["last_updated"]
        if self.edition and edition != self.edition:
            raise SourceError(f"{self.endpoint} moved from {self.edition} to {edition} during the run; run again")
        self.edition = edition
        return body

    def total(self, search: str = "") -> int:
        params = {"search": search} if search else {}
        return self.get(**params, limit=1)["meta"]["results"]["total"]

    def count(self, field: str, search: str, limit: int) -> list[tuple[str, int]]:
        body = self.get(search=search, count=field, limit=limit)
        return [(row["term"], row["count"]) for row in body["results"]]

    def records(self, fields: tuple[str, ...], key: tuple[str, ...], search: str = "") -> list[dict]:
        """Every matching record, cut down to `fields`. `key` names the fields that identify a record.

        FDA may list a record twice, but the same one on two pages means paging went wrong and lost others.
        """
        params = {"search": search} if search else {}
        rows: list[dict] = []
        seen: set[str] = set()
        while True:
            body = self.get(**params, limit=PAGE_SIZE, skip=len(rows))
            page = [{field: record.get(field) for field in fields} for record in body["results"]]
            keys = {json.dumps([row[field] for field in key]) for row in page}
            if keys & seen:
                raise SourceError(f"{self.endpoint} returned a record on two pages; run again")
            seen |= keys
            rows += page
            total = body["meta"]["results"]["total"]
            if len(rows) >= total or not page:
                break
        if len(rows) != total:
            raise SourceError(f"{self.endpoint} reported {total} records but returned {len(rows)}")
        return rows


# ---------------------------------------------------------------- shared helpers


def clean(text: str | None) -> str:
    """FDA's text on one line. FDA serves some Windows-1252 characters (such as ™) as control codes."""
    fixed = re.sub(r"[\x80-\x9f]", lambda m: m[0].encode("latin-1").decode("cp1252", "ignore"), text or "")
    return " ".join(fixed.split())


def slug(text: str) -> str:
    ascii_text = unicodedata.normalize("NFKD", text.lower()).encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9]+", "-", ascii_text).strip("-")


def review_days(record: dict) -> int | None:
    if not record["date_received"] or not record["decision_date"]:
        return None
    days = (date.fromisoformat(record["decision_date"]) - date.fromisoformat(record["date_received"])).days
    return days if days >= 0 else None


def round_half_up(value: float) -> int:
    return math.floor(value + 0.5)


def median_days(records: list[dict]) -> int | None:
    days = [d for d in map(review_days, records) if d is not None]
    return round_half_up(statistics.median(days)) if days else None


def ranked(names: object, limit: int | None = None) -> list[tuple[str, int]]:
    """Most common first. Ties are alphabetical, so the output does not depend on FDA's record order."""
    counts = names if isinstance(names, Counter) else Counter(names)
    return sorted(counts.items(), key=lambda item: (-item[1], item[0]))[:limit]


def as_dicts(pairs: list[tuple[str, int]], label: str) -> list[dict]:
    return [{label: name, "count": count} for name, count in pairs]


def listed(items: list[dict], label: str) -> str:
    """The style used for lists in CSV cells: `QIH (239); LLZ (169)`."""
    return "; ".join(f"{item[label]} ({item['count']})" for item in items)


def group(records: list[dict], field: str) -> dict[str, list[dict]]:
    groups: dict[str, list[dict]] = defaultdict(list)
    for record in records:
        groups[clean(record[field])].append(record)
    return groups


def by_size(groups: dict[str, list[dict]]) -> list[tuple[str, list[dict]]]:
    return sorted(groups.items(), key=lambda item: (-len(item[1]), item[0]))


def flag(value: bool) -> str:
    return "true" if value else "false"


def write_all(files: dict[Path, str]) -> None:
    """Write complete temporary files first, so a failure cannot leave a mix of old and new files."""
    temporary = {path: path.with_name(path.name + ".tmp") for path in files}
    try:
        for path, text in files.items():
            temporary[path].write_bytes(text.encode("utf-8"))
        for path in files:
            os.replace(temporary[path], path)
    finally:
        for leftover in temporary.values():
            leftover.unlink(missing_ok=True)


def as_json(value: dict) -> str:
    return json.dumps(value, indent=2, ensure_ascii=False) + "\n"


def as_csv(rows: list[dict]) -> str:
    out = io.StringIO(newline="")
    writer = csv.DictWriter(out, fieldnames=list(rows[0]), lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)
    return out.getvalue()


def read_json(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def read_csv(path: Path) -> list[dict]:
    with path.open(encoding="utf-8", newline="") as handle:
        return list(csv.DictReader(handle))


def known_pages(path: Path, label: str) -> dict[str, str]:
    """Page links already in a published file. New rows link to the tool's main page instead."""
    return {row[label]: row["seal_url"] for row in read_csv(path)}


# ---------------------------------------------------------------- 510(k)

K510_FIELDS = (
    "k_number", "device_name", "applicant", "product_code", "advisory_committee_description",
    "decision_date", "date_received", "clearance_type", "country_code", "state",
)  # fmt: skip
CLASS_FIELDS = (
    "product_code", "device_name", "medical_specialty_description", "device_class", "regulation_number",
    "gmp_exempt_flag", "life_sustain_support_flag",
)  # fmt: skip


def device_classes(codes: list[str]) -> dict[str, dict]:
    """FDA's name, specialty and regulation for each product code."""
    api = OpenFDA("device/classification")
    rows = api.records(CLASS_FIELDS, ("product_code",), f"product_code:({' OR '.join(codes)})")
    return {row["product_code"]: row for row in rows}


def cleared_between(first_year: str, last_year: str) -> str:
    """openFDA lists De Novo grants (DENG) in the same place, but they are not 510(k) clearances."""
    return f"decision_date:[{first_year}-01-01 TO {last_year}-12-31] AND NOT decision_code:DENG"


def k510_sample(record: dict) -> dict:
    return {
        "kNumber": record["k_number"],
        "deviceName": clean(record["device_name"]),
        "applicant": clean(record["applicant"]),
        "productCode": clean(record["product_code"]),
        "panel": clean(record["advisory_committee_description"]),
        "decisionDate": record["decision_date"],
        "dateReceived": record["date_received"],
        "reviewDays": review_days(record),
        "clearanceType": clean(record["clearance_type"]),
        "country": clean(record["country_code"]),
        "state": clean(record["state"]),
    }


def newest(records: list[dict], limit: int) -> list[dict]:
    return sorted(records, key=lambda r: (r["decision_date"], r["k_number"]), reverse=True)[:limit]


def build_510k(records: list[dict], earlier_years: dict[str, int], classes: dict[str, dict], edition: str) -> dict:
    """`records` is every clearance since 1 January 2024. Medians use all of them, not a sample."""
    panels = []
    for name, rows in by_size(group(records, "advisory_committee_description")):
        if name == "Unknown" or len(rows) < 25:
            continue
        days = [d for d in map(review_days, rows) if d is not None]
        panels.append(
            {
                "slug": slug(name),
                "name": name,
                "total2024To2026": len(rows),
                "medianReviewDays": median_days(rows),
                "avgReviewDays": round_half_up(statistics.mean(days)),
                "sampledCount": len(days),
                "topCodes": as_dicts(ranked((clean(r["product_code"]) for r in rows), 6), "code"),
                "topApplicants": as_dicts(ranked((clean(r["applicant"]) for r in rows), 6), "name"),
                "recentSamples": [k510_sample(r) for r in newest(rows, 8)],
            }
        )
    codes = []
    for code, rows in by_size(group(records, "product_code"))[:50]:
        info = classes[code]
        codes.append(
            {
                "code": code,
                "slug": code.lower(),
                "deviceName": clean(info["device_name"]),
                "medicalSpecialty": clean(info["medical_specialty_description"]),
                "panelSlug": slug(clean(info["medical_specialty_description"])),
                "deviceClass": clean(info["device_class"]),
                "regulationNumber": clean(info["regulation_number"]),
                "gmpExempt": info["gmp_exempt_flag"] == "Y",
                "lifeSustainSupport": info["life_sustain_support_flag"] == "Y",
                "total2024To2026": len(rows),
                "medianReviewDays": median_days(rows),
                "recentSamples": [k510_sample(r) for r in newest(rows, 6)],
            }
        )
    years = Counter(r["decision_date"][:4] for r in records)
    return {
        "source": "Official US FDA openFDA 510(k) Premarket Notification & Device Classification APIs",
        "sourceUrl": "https://open.fda.gov/apis/device/510k/",
        "lastUpdated": edition,
        "window": "2024 to 2026",
        "total2024To2026": len(records),
        "yearlyTotals": earlier_years | dict(sorted(years.items())),
        "overallMedianReviewDays": median_days(records),
        "panels": panels,
        "productCodes": codes,
        "topApplicants": [
            {"name": name, "total2024To2026": count}
            for name, count in ranked((clean(r["applicant"]) for r in records), 40)
        ],
    }


def refresh_510k(data_dir: Path) -> dict[Path, str]:
    api = OpenFDA("device/510k")
    records = api.records(K510_FIELDS, ("k_number",), cleared_between("2024", "2026"))
    earlier = {year: api.total(cleared_between(year, year)) for year in ("2022", "2023")}
    top_codes = [code for code, _ in by_size(group(records, "product_code"))[:50]]
    classes = device_classes(top_codes)
    summary = build_510k(records, earlier, classes, api.edition)

    explorer = f"{SITE}/fda-510k-explorer"
    panels_csv = data_dir / "fda-510k-specialty-panels-2024-2026.csv"
    codes_csv = data_dir / "fda-510k-top-50-product-codes-2024-2026.csv"
    panel_pages, code_pages = known_pages(panels_csv, "slug"), known_pages(codes_csv, "product_code")
    return {
        data_dir / "fda-510k-benchmarks-2024-2026.json": as_json(summary),
        panels_csv: as_csv(
            [
                {
                    "slug": p["slug"],
                    "panel_name": p["name"],
                    "clearances_2024_2026": p["total2024To2026"],
                    "median_review_days": p["medianReviewDays"],
                    "avg_review_days": p["avgReviewDays"],
                    "sampled_count": p["sampledCount"],
                    "top_codes": listed(p["topCodes"], "code"),
                    "top_applicants": listed(p["topApplicants"], "name"),
                    "seal_url": panel_pages.get(p["slug"], explorer),
                }
                for p in summary["panels"]
            ]
        ),
        codes_csv: as_csv(
            [
                {
                    "product_code": c["code"],
                    "device_name": c["deviceName"],
                    "medical_specialty": c["medicalSpecialty"],
                    "device_class": c["deviceClass"],
                    "regulation_number": f"21 CFR {c['regulationNumber']}" if c["regulationNumber"] else "",
                    "gmp_exempt": flag(c["gmpExempt"]),
                    "life_sustaining": flag(c["lifeSustainSupport"]),
                    "clearances_2024_2026": c["total2024To2026"],
                    "median_review_days": c["medianReviewDays"],
                    "seal_url": code_pages.get(c["code"], explorer),
                }
                for c in summary["productCodes"]
            ]
        ),
    }


# ---------------------------------------------------------------- PMA

PMA_FIELDS = (
    "pma_number", "supplement_number", "supplement_type", "applicant", "advisory_committee_description",
    "date_received", "decision_date",
)  # fmt: skip
# FDA's supplement types for each track. An unlisted type stops the build instead of being dropped.
PMA_TRACKS = {
    "original-pma": ("",),
    "30-day-notice": ("30-Day Notice",),
    "180-day-supplement": ("Normal 180 Day Track", "Normal 180 Day Track No User Fee"),
    "real-time-supplement": ("Real-Time Process",),
    "135-day-review-track": ("135 Review Track For 30-Day Notice",),
    "special-cbe-supplement": ("Special (Immediate Track)",),
    "panel-track-supplement": ("Panel Track",),
}


def build_pma(records: list[dict], all_time: int, previous: dict, edition: str) -> tuple[dict, list[dict]]:
    """`previous` supplies the descriptions of the tracks, which are Seal's text, not FDA data."""
    types = group(records, "supplement_type")
    unknown = set(types) - {term for terms in PMA_TRACKS.values() for term in terms}
    if unknown:
        raise SourceError(f"PMA supplement types not assigned to a track: {sorted(unknown)}")
    tracks = []
    for track in previous["supplementTracks"]:
        terms = PMA_TRACKS[track["slug"]]
        rows = [row for term in terms for row in types.get(term, [])]
        counts = {"count2024To2026": len(rows), "medianReviewDays": median_days(rows)}
        tracks.append(track | {"rawTerm": "; ".join(terms)} | counts)
    originals = types.get("", [])
    summary = previous | {
        "lastUpdated": edition,
        "totalHistoricalRecords": all_time,
        "total2024To2026": len(records),
        "originalPmas2024To2026": len(originals),
        "overallMedianReviewDays": median_days(records),
        "originalMedianReviewDays": median_days(originals),
        "supplementTracks": tracks,
        "topApplicants": as_dicts(ranked((clean(r["applicant"]) for r in records), 25), "name"),
    }
    panels = [
        {
            "slug": slug(name),
            "panel_name": name,
            "decisions_2024_2026": len(rows),
            "original_pmas_2024_2026": sum(not r["supplement_number"] for r in rows),
            "median_review_days": median_days(rows),
            "top_applicant": ranked(clean(r["applicant"]) for r in rows)[0][0],
        }
        for name, rows in by_size(group(records, "advisory_committee_description"))
        if name != "Unknown" and len(rows) >= 10
    ]
    return summary, panels


def refresh_pma(data_dir: Path) -> dict[Path, str]:
    api = OpenFDA("device/pma")
    decided = "decision_date:[2024-01-01 TO 2026-12-31]"
    records = api.records(PMA_FIELDS, ("pma_number", "supplement_number"), decided)
    summary_json = data_dir / "fda-pma-summary.json"
    tracks_csv = data_dir / "fda-pma-supplement-tracks-2024-2026.csv"
    panels_csv = data_dir / "fda-pma-specialty-panels-2024-2026.csv"
    summary, panels = build_pma(records, api.total(), read_json(summary_json), api.edition)
    track_pages, panel_pages = known_pages(tracks_csv, "slug"), known_pages(panels_csv, "slug")
    explorer = f"{SITE}/fda-pma-explorer"
    return {
        summary_json: as_json(summary),
        tracks_csv: as_csv(
            [
                {
                    "slug": t["slug"],
                    "track_label": t["label"],
                    "decisions_2024_2026": t["count2024To2026"],
                    "median_review_days": t["medianReviewDays"],
                    "statutory_clock": t["statutoryClock"],
                    "use_case": t["useCase"],
                    "seal_url": track_pages.get(t["slug"], explorer),
                }
                for t in summary["supplementTracks"]
            ]
        ),
        panels_csv: as_csv([p | {"seal_url": panel_pages.get(p["slug"], explorer)} for p in panels]),
    }


# ---------------------------------------------------------------- drug shortages

SHORTAGE_FIELDS = (
    "generic_name", "status", "therapeutic_category", "dosage_form", "presentation", "package_ndc", "company_name",
    "availability", "shortage_reason", "related_info", "initial_posting_date", "update_date", "openfda",
)  # fmt: skip
STATUS_ORDER = ("Current", "Resolved", "To Be Discontinued")
# Routes that mean a product is injected. Eye drops, inhalations and bladder rinses are not.
INJECTED_ROUTES = {
    "EPIDURAL", "INFILTRATION", "INTRA-ARTERIAL", "INTRA-ARTICULAR", "INTRACAVERNOUS", "INTRADERMAL", "INTRALESIONAL",
    "INTRAMUSCULAR", "INTRAPERITONEAL", "INTRATHECAL", "INTRAVENOUS", "INTRAVITREAL", "PERINEURAL", "SUBCUTANEOUS",
}  # fmt: skip


# These forms do not say how a product is given, and FDA's shortage record sometimes has no route.
FORMS_WITHOUT_A_ROUTE = {"", "Emulsion", "Kit", "Powder", "Powder, For Solution", "Solution", "Suspension"}
# Read from FDA's NDC directory or the product label. True means injected.
CHECKED_ROUTES = {
    "Maraviroc Solution": False,  # Selzentry oral solution
    "Sodium Oxybate Solution": False,  # oral solution
    "Streptozocin Powder, For Solution": True,  # Zanosar, listed as intravenous
}


def iso_date(us_date: str | None) -> str:
    match = re.fullmatch(r"(\d{2})/(\d{2})/(\d{4})", us_date or "")
    if not match:
        raise SourceError(f"unexpected date {us_date!r}")
    return f"{match[3]}-{match[1]}-{match[2]}"


def is_injectable(rows: list[dict]) -> bool:
    """FDA's name or dosage form says so, or FDA lists an injected route for one of the products."""
    name, forms = clean(rows[0]["generic_name"]), {clean(r["dosage_form"]) for r in rows}
    routes = {route for r in rows for route in (r["openfda"] or {}).get("route", [])}
    if re.search(r"inject|infusion", " ".join([name, *forms]), re.IGNORECASE) or routes & INJECTED_ROUTES:
        return True
    if not routes and forms & FORMS_WITHOUT_A_ROUTE:
        if name not in CHECKED_ROUTES:
            raise SourceError(f"FDA gives no route for {name!r}: check its label, then add it to CHECKED_ROUTES")
        return CHECKED_ROUTES[name]
    return False


def shortage_presentation(row: dict) -> dict:
    optional = {
        "availability": clean(row["availability"]),
        "reason": clean(row["shortage_reason"]),
        "relatedInfo": clean(row["related_info"]),
        "updateDate": iso_date(row["update_date"]),
    }
    return {
        "ndc": clean(row["package_ndc"]),
        "company": clean(row["company_name"]),
        "presentation": clean(row["presentation"]),
        "status": row["status"],
    } | {key: value for key, value in optional.items() if value}


def build_shortages(records: list[dict], edition: str) -> dict:
    drugs = []
    for name, rows in group(records, "generic_name").items():
        statuses = {r["status"] for r in rows}
        if not name or not statuses <= set(STATUS_ORDER):
            raise SourceError(f"unexpected drug name or status: {name!r} {sorted(statuses)}")
        status = min(statuses, key=STATUS_ORDER.index)
        presentations = sorted(
            map(shortage_presentation, rows),
            key=lambda p: (STATUS_ORDER.index(p["status"]), p["company"], p["ndc"], json.dumps(p)),
        )
        drugs.append(
            {
                "slug": slug(name)[:72],
                "genericName": name,
                "status": status,
                "categories": sorted({clean(c) for r in rows for c in r["therapeutic_category"] or []}) or ["Other"],
                "dosageForms": sorted({clean(r["dosage_form"]) for r in rows} - {""}),
                "isInjectable": is_injectable(rows),
                "eligible503b": status == "Current",
                "ndcCount": len(rows),
                "currentNdcCount": sum(r["status"] == "Current" for r in rows),
                "manufacturers": sorted({clean(r["company_name"]) for r in rows}),
                "initialPosted": min(iso_date(r["initial_posting_date"]) for r in rows),
                "lastUpdated": max(iso_date(r["update_date"]) for r in rows),
                "shortageReasons": sorted({p["reason"] for p in presentations if "reason" in p}),
                "presentations": presentations,
            }
        )
    if len({d["slug"] for d in drugs}) != len(drugs):
        raise SourceError("two drugs share a slug")
    drugs.sort(key=lambda d: (STATUS_ORDER.index(d["status"]), -d["ndcCount"], d["genericName"]))
    categories = [
        {
            "slug": slug(category),
            "name": category,
            "totalDrugs": len(members),
            "currentDrugs": sum(d["status"] == "Current" for d in members),
            "injectableDrugs": sum(d["isInjectable"] for d in members),
            "totalNdcs": sum(d["ndcCount"] for d in members),
        }
        for category in sorted({c for d in drugs for c in d["categories"]})
        if len(members := [d for d in drugs if category in d["categories"]]) >= 3
    ]
    by_status = Counter(d["status"] for d in drugs)
    return {
        "source": "US FDA Drug Shortages Database via openFDA (api.fda.gov/drug/shortages)",
        "sourceUrl": "https://open.fda.gov/apis/drug/drugshortages/",
        "lastUpdated": edition,
        "totalNdcs": len(records),
        "totalDrugs": len(drugs),
        "currentDrugsCount": by_status["Current"],
        "resolvedDrugsCount": by_status["Resolved"],
        "discontinuedDrugsCount": by_status["To Be Discontinued"],
        "injectableCurrentCount": sum(d["status"] == "Current" and d["isInjectable"] for d in drugs),
        "byCategory": sorted(categories, key=lambda c: (-c["currentDrugs"], -c["totalNdcs"], c["name"])),
        "drugs": drugs,
    }


def refresh_shortages(data_dir: Path) -> dict[Path, str]:
    api = OpenFDA("drug/shortages")
    # FDA lists some NDCs more than once, so only the whole record identifies one.
    summary = build_shortages(api.records(SHORTAGE_FIELDS, SHORTAGE_FIELDS), api.edition)
    drugs_csv = data_dir / "fda-drug-shortages.csv"
    pages, explorer = known_pages(drugs_csv, "generic_name"), f"{SITE}/fda-drug-shortages"
    return {
        data_dir / "fda-drug-shortages.json": as_json(summary),
        drugs_csv: as_csv(
            [
                {
                    "generic_name": d["genericName"],
                    "status": d["status"],
                    "eligible_503b": flag(d["eligible503b"]),
                    "is_sterile_injectable": flag(d["isInjectable"]),
                    "dosage_forms": "; ".join(d["dosageForms"]),
                    "categories": "; ".join(d["categories"]),
                    "active_ndcs": d["currentNdcCount"],
                    "total_ndcs": d["ndcCount"],
                    "initial_posted": d["initialPosted"],
                    "last_updated": d["lastUpdated"],
                    "manufacturers": "; ".join(d["manufacturers"]),
                    "seal_url": pages.get(d["genericName"], explorer) if d["status"] == "Current" else explorer,
                }
                for d in summary["drugs"]
            ]
        ),
    }


# ---------------------------------------------------------------- MAUDE adverse event reports

MAKER = "device.manufacturer_d_name.exact"
MAUDE_WINDOW = "date_received:[20250101 TO 20261231]"
NOT_A_MAKER = {"", "unknown", "none", "n-a", "na", "not-available", "confidential"}


def merge_spellings(names: list[tuple[str, int]]) -> list[dict]:
    """Combine names that differ only in capitals, accents or punctuation: FDA counts each separately.

    Names keep FDA's spelling, preferring a mixed-case one to all capitals.
    """
    makers: dict[str, dict] = {}
    for name, count in sorted(names, key=lambda item: (-item[1], item[0])):
        key = slug(name)
        if key in NOT_A_MAKER:
            continue
        maker = makers.setdefault(key, {"slug": key, "spellings": {}, "count": 0})
        maker["spellings"][name] = count
        maker["count"] += count
    for maker in makers.values():
        mixed_case = [s for s in maker["spellings"] if s != s.upper()]
        maker["name"] = clean((mixed_case or list(maker["spellings"]))[0])
    return sorted(makers.values(), key=lambda m: (-m["count"], m["slug"]))


def searchable(text: str) -> bool:
    """openFDA refuses a letter such as Ö, and a quote or backslash would end the quoted name early."""
    return text.isascii() and not set(text) & {'"', "\\"}


def with_all_spellings(api: OpenFDA, maker: dict) -> dict:
    """The maker with every spelling FDA has for it (among the 100 commonest matches) and their counts."""
    # The longest run of words openFDA will search for: "NOBEL BIOCARE AB" in "NOBEL BIOCARE AB GÖTEBORG".
    runs: list[list[str]] = [[]]
    for word in next(iter(maker["spellings"])).split():
        if searchable(word):
            runs[-1].append(word)
        else:
            runs.append([])
    phrase = " ".join(max(runs, key=len))
    names = api.count(MAKER, f'{MAUDE_WINDOW} AND device.manufacturer_d_name:"{phrase}"', KEYLESS_COUNT_LIMIT)
    return merge_spellings([(name, count) for name, count in names if slug(name) == maker["slug"]])[0]


def maker_search(api: OpenFDA, spellings: dict[str, int]) -> str:
    """Reports naming the maker under any of its spellings.

    A spelling openFDA cannot search for is left out only if it is under 0.1% of the maker's reports.
    """
    searches = []
    for spelling, count in spellings.items():
        if searchable(spelling):
            searches.append(f'{MAKER}:"{spelling}"')
            continue
        # A wildcard could match other makers too, so it must find exactly what FDA counts for the name.
        wildcard = f"{MAKER}:{re.sub(r'[^A-Za-z0-9]+', '*', spelling)}"
        if api.total(f"{MAUDE_WINDOW} AND {wildcard}") == count:
            searches.append(wildcard)
        elif count * 1000 >= sum(spellings.values()):
            raise SourceError(f"cannot search openFDA for exactly {spelling!r}")
    return f"{MAUDE_WINDOW} AND ({' OR '.join(searches)})"


def event_types(api: OpenFDA, search: str) -> dict[str, int]:
    """The total and its parts come from the same search, so the parts can never exceed the total."""
    counts = dict(api.count("event_type.exact", search, 20))
    result = {
        "total2025To2026": api.total(search),
        "malfunctions": counts.get("Malfunction", 0),
        "injuries": counts.get("Injury", 0),
        "deaths": counts.get("Death", 0),
    }
    if sum(counts.values()) > result["total2025To2026"]:
        raise SourceError(f"event types add up to more than the total for {search}")
    return result


def top_product_codes(api: OpenFDA, search: str, limit: int) -> list[tuple[str, int]]:
    """FDA's three-letter codes. Some reports hold a placeholder such as "-", or a code such as "BRy"."""
    codes: Counter = Counter()
    for code, count in api.count("device.device_report_product_code.exact", search, KEYLESS_COUNT_LIMIT):
        if re.fullmatch("[A-Za-z]{3}", code):
            codes[code.upper()] += count
    return ranked(codes, limit)


def top_problems(api: OpenFDA, search: str, limit: int) -> list[dict]:
    return as_dicts([(clean(n), c) for n, c in api.count("product_problems.exact", search, limit)], "name")


def build_maude_sample(report: dict, classes: dict[str, dict]) -> dict:
    device = (report.get("device") or [{}])[0]
    texts = report.get("mdr_text") or []
    described = [t["text"] for t in texts if "description" in t.get("text_type_code", "").lower()]
    summary = clean((described or [t["text"] for t in texts] or [""])[0])
    code = clean(device.get("device_report_product_code"))
    received = report["date_received"]
    return {
        "reportNumber": report["report_number"],
        "dateReceived": f"{received[:4]}-{received[4:6]}-{received[6:]}",
        "eventType": clean(report.get("event_type")),
        "manufacturer": clean(device.get("manufacturer_d_name")),
        "brandName": clean(device.get("brand_name")),
        "genericName": clean(device.get("generic_name")),
        "productCode": code,
        "specialty": clean(classes.get(code, {}).get("medical_specialty_description")) or "Unknown",
        "problems": [clean(p) for p in report["product_problems"]],
        "summary": summary if len(summary) <= 220 else summary[:219].rstrip() + "…",
    }


def refresh_maude(data_dir: Path) -> dict[Path, str]:
    api = OpenFDA("device/event")
    all_time = api.total()
    overall = event_types(api, MAUDE_WINDOW)
    parts = overall["malfunctions"] + overall["injuries"] + overall["deaths"]
    # Rarer spellings can lift a maker into the top 30, so count them all for the 45 likeliest first.
    likeliest = merge_spellings(api.count(MAKER, MAUDE_WINDOW, KEYLESS_COUNT_LIMIT))[:45]
    makers = sorted((with_all_spellings(api, m) for m in likeliest), key=lambda m: (-m["count"], m["slug"]))[:30]
    codes = [code for code, _ in top_product_codes(api, MAUDE_WINDOW, 30)]
    newest_reports = api.get(
        search=f"{MAUDE_WINDOW} AND _exists_:product_problems AND _exists_:mdr_text.text",
        sort="date_received:desc",
        limit=30,
    )["results"]
    sample_codes = {d.get("device_report_product_code") for r in newest_reports for d in r.get("device") or []}
    classes = device_classes(sorted(set(codes) | {c for c in sample_codes if c and len(c) == 3}))

    top_makers = []
    for maker in makers:
        search = maker_search(api, maker["spellings"])
        types = event_types(api, search)
        top_makers.append(
            {"slug": maker["slug"], "name": maker["name"], "queryTerm": next(iter(maker["spellings"]))}
            | types
            | {
                "topProductCodes": as_dicts(top_product_codes(api, search, 5), "code"),
                "topProblems": top_problems(api, search, 5),
            }
        )
    top_codes = []
    for code in codes:
        search = f"{MAUDE_WINDOW} AND device.device_report_product_code.exact:{code}"
        code_makers = merge_spellings(api.count(MAKER, search, KEYLESS_COUNT_LIMIT))[:5]
        info = classes[code]
        top_codes.append(
            {
                "code": code,
                "deviceName": clean(info["device_name"]),
                "specialty": clean(info["medical_specialty_description"]),
            }
            | event_types(api, search)
            | {
                "topManufacturers": as_dicts([(m["name"], m["count"]) for m in code_makers], "name"),
                "topProblems": top_problems(api, search, 5),
            }
        )
    specialties = api.count("device.openfda.medical_specialty_description.exact", MAUDE_WINDOW, 20)
    summary = {
        "source": "US FDA MAUDE Medical Device Adverse Event Reports (openFDA)",
        "sourceUrl": "https://open.fda.gov/apis/device/event/",
        "lastUpdated": api.edition,
        "window": "2025 to 2026",
        "totalHistoricalRecords": all_time,
        "total2025To2026": overall["total2025To2026"],
        "malfunctions2025To2026": overall["malfunctions"],
        "injuries2025To2026": overall["injuries"],
        "deaths2025To2026": overall["deaths"],
        "other2025To2026": overall["total2025To2026"] - parts,
        "byYear": [
            {"year": str(year), "count": api.total(f"date_received:[{year}0101 TO {year}1231]")}
            for year in range(2021, 2027)
        ],
        "topSpecialties": as_dicts([(clean(n), c) for n, c in specialties if n != "Unknown"][:15], "name"),
        "topProblems": top_problems(api, MAUDE_WINDOW, 20),
        "topProductCodes": sorted(top_codes, key=lambda c: (-c["total2025To2026"], c["code"])),
        "topManufacturers": sorted(top_makers, key=lambda m: (-m["total2025To2026"], m["slug"])),
        "recentSamples": [build_maude_sample(r, classes) for r in newest_reports],
    }
    return {
        data_dir / "fda-maude-summary.json": as_json(summary),
        data_dir / "fda-maude-top-problems.csv": as_csv(summary["topProblems"]),
        data_dir / "fda-maude-top-manufacturers.csv": as_csv(
            [
                m
                | {
                    "topProductCodes": listed(m["topProductCodes"], "code"),
                    "topProblems": listed(m["topProblems"], "name"),
                }
                for m in summary["topManufacturers"]
            ]
        ),
    }


REFRESHERS = {"510k": refresh_510k, "pma": refresh_pma, "shortages": refresh_shortages, "maude": refresh_maude}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("dataset", nargs="+", choices=REFRESHERS, help="which datasets to rebuild")
    parser.add_argument("--data-dir", type=Path, default=DATA_DIR, help="folder to update (default: data/)")
    args = parser.parse_args()
    for name in args.dataset:
        files = REFRESHERS[name](args.data_dir)
        write_all(files)
        print(f"{name}: wrote {', '.join(path.name for path in files)}")


if __name__ == "__main__":
    main()
