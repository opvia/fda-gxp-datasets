#!/usr/bin/env python3
"""What must be true of every file in data/, and of the figures in README.md.

    python3 scripts/validate_datasets.py

lists each problem with its file, row and column (row 1 is the header), and exits
with status 1 if there are any. Every file in data/ must be described here.
`dataset_checks.py` explains the notation and does the checking.

Each function takes d, which holds all the files by name. After it comes r, a CSV
row, or x, a JSON item; p is the item that contains x.
"""

from __future__ import annotations

import re
import sys
import unicodedata
from collections.abc import Iterable
from datetime import date
from itertools import zip_longest
from pathlib import Path
from typing import Any

from dataset_checks import Counts, Data, Day, Flag, Many, Rate, Text, Type, Whole
from dataset_checks import Document, Items, RowsOf, Schema, Table, validate
from dataset_checks import count, find, percent, select, tally, total

ROOT = Path(__file__).resolve().parents[1]
SEAL = "https://seal.run/tools"


def one_of(*values: str, **options: Any) -> Text:
    return Text(values=frozenset(values), **options)


def like(kind: str, pattern: str, **options: Any) -> Text:
    return Text(pattern=pattern, kind=kind, **options)


def each(kind: Type, names: str) -> dict[str, Type]:
    """The same Type for several names."""
    return dict.fromkeys(names.split(), kind)


def same(columns: dict[str, Type]) -> dict[str, tuple[Type, str]]:
    """Columns that have the same name in the JSON copy."""
    return {name: (kind, name) for name, kind in columns.items()}


def named_counts(key: str, name: str = "name") -> Any:
    """The source of a cell such as "QIH (239); LLZ (169)": a JSON list of names and counts."""
    return lambda x: [f"{y[name]} ({y['count']})" for y in x[key]]


def copy(r: dict, **columns: str) -> dict:
    """Cells of a CSV row under their JSON names."""
    return {name: r[column] for name, column in columns.items()}


def without_accents(text: str) -> str:
    return "".join(x for x in unicodedata.normalize("NFKD", text) if not unicodedata.combining(x))


def slug(*names: str | None) -> str:
    """The name of a page on seal.run."""
    return re.sub(r"[^a-z0-9]+", "-", without_accents(" ".join(filter(None, names))).lower()).strip("-")


def words(text: str) -> set[str]:
    """The words of a name as FDA writes them in a link: without punctuation, and mostly without small words."""
    return {*re.sub(r"[^a-z0-9 -]", "", without_accents(text).lower()).replace("-", " ").split()} - {
        "a", "an", "as", "at", "by", "for", "from", "in", "into", "is", "of", "on", "or", "that", "the", "to", "with"
    }


def fits_link(name: str, url: str) -> bool:
    """Whether three quarters of the words in the shorter of the two are also in the other."""
    names, link = words(name), words(re.sub(r"(-\d+)+$", "", last(url)))
    return 4 * len(names & link) >= 3 * min(len(names), len(link))


def not_after_update(column: str, file: str, key: str = "lastUpdated") -> dict[str, Any]:
    """The rule that a date is no later than the day on which the file was updated."""
    return {f"{column} is after {file} was updated": lambda d, r: not r[column] or r[column] <= day(d[file][key])}


def ranking(published: list[dict], counts: Iterable[int], size: int, key: str = "count") -> list[dict]:
    """The published items, each with the count that belongs in its place if these are the highest `size` counts."""
    highest = sorted(counts, reverse=True)[:size]
    return [{**x, key: number} for x, number in zip_longest(published, highest, fillvalue={})]


def last(url: str) -> str:
    return url.rsplit("/", 1)[1]


def later(*days: Any) -> Any:
    return max(filter(None, days), default=None)


def day(text: str) -> date:
    return date.fromisoformat(text)


def in_words(text: str) -> str:
    """2 December 2026 for 2026-12-02."""
    return "{0.day} {0:%B %Y}".format(day(text))


def years(rows: list[dict], column: str) -> tuple[str, str]:
    """The first and the last year in a column of dates."""
    days = [r[column] for r in rows]
    return str(min(days).year), str(max(days).year)


# fmt: off

TEXT, COUNT, RATE, FLAG, DATE = Text(), Whole(), Rate(), Flag(), Day()
NOTE, ANY_DATE = Text(optional=True), Day(optional=True)
PERCENT = Whole(high=100)
YEAR = like("a year", r"20\d\d")
SLUG = like("a slug", r"[a-z0-9]+(-[a-z0-9]+)*-?")  # long names are cut, sometimes after a hyphen
LINK = like("a link", r"https://\S+")
APPLICATION = like("a six-digit application number", r"\d{6}")
PRODUCT_CODE = like("a three-letter product code", r"[A-Z]{3}")
REGULATION = like("a device regulation such as 878.4810", r"8\d\d\.\d{4}", optional=True)
DEVICE_CLASS = one_of("1", "2", "3", "U")
PANEL = one_of(
    "Anesthesiology", "Cardiovascular", "Clinical Chemistry", "Clinical Toxicology", "Dental", "Ear, Nose, Throat",
    "Gastroenterology, Urology", "General Hospital", "General, Plastic Surgery", "Hematology", "Immunology",
    "Medical Genetics", "Microbiology", "Neurology", "Obstetrics/Gynecology", "Ophthalmic", "Orthopedic", "Pathology",
    "Physical Medicine", "Radiology", "Unknown",  # openFDA's own word
)
PANEL_SLUG = one_of(*map(slug, PANEL.values))
NAMED_COUNTS = Many(like("a name with its count, such as QIH (239)", r".+ \([1-9]\d*\)"))
NAME_COUNT = {"name": TEXT, "count": COUNT}
CODE_COUNT = {"code": PRODUCT_CODE, "count": COUNT}

FILES: dict[str, Table | Document] = {}

# EU and UK GMP non-compliance reports.

NCRS, EU = "eu-uk-gmp-ncrs.csv", "eu-uk-gmp-summary.json"
EMA, MHRA = "EMA EudraGMDP", "UK MHRA-GMDP"
EU_ACTIONS = {
    "prohibition-of-supply": "Prohibition of Supply", "withdrawal-gmpc": "Withdrawal of GMP Certificate",
    "suspension-revocation-mia": "MIA Suspension / Revocation",
    "suspension-revocation-ma": "Marketing Authorisation Action", "batch-recall": "Batch Recall Assessment / Action",
    "cep-suspension": "EDQM CEP Suspension / Voiding", "suspension-clinical-trials": "Suspension of Clinical Trials",
    "other": "Other",
}
EU_DEFICIENCY = one_of(
    "cross-contamination-premises", "documentation-data-integrity", "pharmaceutical-quality-system",
    "quality-control-oos-testing", "qualification-validation-annex-15", "sterility-assurance-annex-1",
    "outsourced-activities-suppliers", "qp-batch-certification-annex-16", "computerised-systems-annex-11",
    "complaints-recalls-chapter-8",
)
FILES[NCRS] = Table(
    key="slug", at_least=89, ranked_by="issueDate",
    columns={
        "slug": SLUG,
        "authority": one_of(  # one name for each, so that rows can be grouped by it
            "Agency For Medicinal Products And Medical Devices Of Croatia",
            "Austrian Agency For Health And Food Safety", "Austrian Federal Office For Safety In Health Care",
            "Bezirksregierung Duesseldorf",
            "Chief Pharmaceutical Inspectorate", "Federal Agency For Medicines And Health Products",
            "Finnish Medicines Agency", "Health And Youth Care Inspectorate", "Health Products Regulatory Authority",
            "Italian Medicines Agency", "Landesamt Fuer Gesundheit Und Soziales", "Malta Medicines Authority",
            "Medicines Evaluation Board", "Medicines and Healthcare products Regulatory Agency (MHRA)",
            "National Agency For The Safety Of Medicine And Health Products",
            "National Authority Of Medicines And Health Products",
            "National Authority Of Medicines And Medical Devices", "National Centre For Public Health And Pharmacy",
            "National Institute of Pharmacy and Nutrition",
            "Norwegian Medical Products Agency", "Pharmaceutical Services Ministry Of Health",
            "Spanish Agency Of Medicines And Medical Devices", "State Institute for Drug Control",
            "Swedish Medical Products Agency", "Swissmedic, Swiss Agency for Therapeutic Products",
            "Thuringian State Authority for Consumer Protection",
        ),
        "source": one_of(EMA, MHRA),
        "reportNumber": TEXT,
        "reportRef": SLUG,
        "issueDate": DATE,
        "inspectionDate": DATE,
        "manufacturer": TEXT,
        "country": TEXT,
        "actionTaken": Many(one_of(*EU_ACTIONS.values(), "Non-Compliance Statement Issued")),
        "scope": Many(one_of(
            "Human Medicinal Products", "Human Investigational Medicinal Products", "Veterinary Medicinal Products",
            "Not stated",
        )),
        "deficiencies": Many(one_of(*EU_DEFICIENCY.values, "other")),
        "sourceUrl": LINK,
        "sealUrl": LINK,
    },
    equal={
        "slug": lambda d, r: (
            f"eu-{r['reportRef']}-{slug(r['manufacturer'].replace('&', ' and '))[:36]}" if r["source"] == EMA
            else f"mhra-{r['reportRef']}"
        ),
        "sourceUrl": lambda d, r: (
            d[EU]["eudraSourceUrl"] if r["source"] == EMA else f"{d[EU]['mhraSourceUrl']}/{r['reportRef']}"
        ),
        "sealUrl": lambda d, r: f"{SEAL}/eu-uk-gmp-inspections/report/{r['slug']}",
    },
    rules={
        "authority is not the MHRA, although {source} is the source":
            lambda d, r: r["source"] != MHRA or "MHRA" in r["authority"],
        "inspectionDate is after the report was issued on {issueDate}":
            lambda d, r: r["inspectionDate"] <= r["issueDate"],
        **not_after_update("issueDate", EU),
    },
)
FILES[EU] = Document(
    {
        "lastUpdated": DATE, **each(TEXT, "eudraSource mhraSource mcpTool"),
        **each(LINK, "eudraSourceUrl mhraSourceUrl interactiveExplorer apiEndpoint"),
        **each(COUNT, "totalNcrs euNcrCount ukMhraNcrCount prohibitionOfSupplyCount sterilityOrContaminationCount"),
        **each(COUNT, "dataIntegrityOrPqsCount uniqueManufacturers uniqueCountries uniqueAuthorities"),
        "byYear": [{"year": YEAR, **each(COUNT, "total eu uk")}],
        "byAction": [{"slug": SLUG, "label": TEXT, "count": COUNT}],
        "deficiencies": Items({
            "slug": EU_DEFICIENCY, **each(TEXT, "label shortLabel euGmpRef learnHref learnLabel summary"),
            "mhraChapters": Many(TEXT), "qpChecklist": Many(TEXT), "ncrSharePct": PERCENT,
            **each(COUNT, "ncrCount euNcrCount ukNcrCount mhraTotalCitations mhra2019Citations mhra2018Citations"),
            **each(COUNT, "mhraCritical mhraMajor mhraOther"),
            "topMhraClauses": Items(
                {**each(TEXT, "chapter reference"), **each(COUNT, "total c2019 c2018 critical major other")}, 8, "total"
            ),
            "topCountries": Items({"name": TEXT, "slug": SLUG, "count": COUNT}, 8, "count", at_least=1),
            "reportIds": Many(SLUG),
        }, 10, "ncrCount"),
        "mhraRegister": {
            "sourceUrl": LINK, **each(DATE, "snapshotDate latestInspectionDate"),
            **each(COUNT, "totalRecords gmpcCount nonCompliantCount countriesCount"),
            "topCountries": Items({
                "name": TEXT, "slug": SLUG, **each(COUNT, "total gmpc nonCompliant"), "latestInspection": DATE,
            }, 20, "total"),
        },
    },
    equal={
        "totalNcrs": lambda d: len(d[NCRS]),
        "euNcrCount": lambda d: count(d[NCRS], source=EMA),
        "ukMhraNcrCount": lambda d: count(d[NCRS], source=MHRA),
        "prohibitionOfSupplyCount": lambda d: count(d[NCRS], actionTaken="Prohibition of Supply"),
        "sterilityOrContaminationCount": lambda d: count(
            d[NCRS], deficiencies={"cross-contamination-premises", "sterility-assurance-annex-1"}
        ),
        "dataIntegrityOrPqsCount": lambda d: count(
            d[NCRS], deficiencies={"documentation-data-integrity", "pharmaceutical-quality-system"}
        ),
        "uniqueManufacturers": lambda d: len({r["manufacturer"].lower() for r in d[NCRS]}),
        "uniqueCountries": lambda d: len({r["country"] for r in d[NCRS]}),
        "uniqueAuthorities": lambda d: len({r["authority"] for r in d[NCRS]}),
        "byYear": lambda d: [
            {"year": str(year), "total": len(rows), "eu": count(rows, source=EMA), "uk": count(rows, source=MHRA)}
            for year in sorted({r["issueDate"].year for r in d[NCRS]})
            for rows in [[r for r in d[NCRS] if r["issueDate"].year == year]]
        ],
        "byAction": lambda d: sorted((
            {"slug": key, "label": label, "count": count(d[NCRS], actionTaken=label)}
            for key, label in EU_ACTIONS.items()
        ), key=lambda x: -x["count"]),
        "deficiencies[].ncrCount": lambda d, x: count(d[NCRS], deficiencies=x["slug"]),
        "deficiencies[].ncrSharePct": lambda d, x: percent(count(d[NCRS], deficiencies=x["slug"]), len(d[NCRS])),
        "deficiencies[].euNcrCount": lambda d, x: count(d[NCRS], deficiencies=x["slug"], source=EMA),
        "deficiencies[].ukNcrCount": lambda d, x: count(d[NCRS], deficiencies=x["slug"], source=MHRA),
        "deficiencies[].reportIds": lambda d, x: [r["slug"] for r in select(d[NCRS], deficiencies=x["slug"])],
        "deficiencies[].topCountries": lambda d, x: ranking(
            x["topCountries"], tally(r["country"] for r in select(d[NCRS], deficiencies=x["slug"])).values(), 8
        ),
        "deficiencies[].topCountries[].count":
            lambda d, p, x: count(d[NCRS], deficiencies=p["slug"], country=x["name"]),
        "deficiencies[].topCountries[].slug": lambda d, p, x: slug(x["name"]),
        "deficiencies[].mhraTotalCitations": lambda d, x: x["mhra2018Citations"] + x["mhra2019Citations"],
        "deficiencies[].mhraOther": lambda d, x: x["mhraTotalCitations"] - x["mhraCritical"] - x["mhraMajor"],
        "deficiencies[].topMhraClauses[].total": lambda d, p, x: x["c2018"] + x["c2019"],
        "deficiencies[].topMhraClauses[].other": lambda d, p, x: x["total"] - x["critical"] - x["major"],
        "mhraRegister.totalRecords":
            lambda d: d[EU]["mhraRegister"]["gmpcCount"] + d[EU]["mhraRegister"]["nonCompliantCount"],
        "mhraRegister.nonCompliantCount": lambda d: count(d[NCRS], source=MHRA),
        "mhraRegister.topCountries[].total": lambda d, x: x["gmpc"] + x["nonCompliant"],
        "mhraRegister.topCountries[].nonCompliant": lambda d, x: count(d[NCRS], source=MHRA, country=x["name"]),
        "mhraRegister.topCountries[].slug": lambda d, x: slug(x["name"]),
        "mhraRegister.latestInspectionDate":
            lambda d: max(x["latestInspection"] for x in d[EU]["mhraRegister"]["topCountries"]),
    },
)

# FDA complete response letters. The summary repeats letters in four places; only their excerpts are not in the CSV.

LETTERS, CRL = "fda-complete-response-letters-2020-2026.csv", "fda-crl-summary.json"
SPONSORS, SHORTCOMINGS = "fda-crl-top-sponsors.csv", "fda-crl-deficiencies-summary.csv"
REASON = one_of(
    "product-quality-cmc", "facility-inspections", "clinical-efficacy-safety", "nonclinical-toxicology",
    "device-human-factors", "microbiology-sterility", "clinical-pharmacology-be", "rems-risk-management",
)
QUALITY = {"product-quality-cmc", "facility-inspections", "microbiology-sterility"}
LETTER = {"id": SLUG, "ex": NOTE, **each(Type(optional=True), "a at c dt y s ct d f")}  # `letter` checks these nine


def letter(d: Data, x: dict) -> dict:
    row = find(d[LETTERS], letter_id=x["id"])
    return x | {"ct": row["center"] or ""} | copy(
        row, a="application_number", at="application_type", c="company_name", dt="letter_date", y="year",
        s="approval_status", d="deficiencies", f="pdf_file",
    )


def sponsor_letters(d: Data, r: dict) -> list:
    return [find(d[LETTERS], letter_id=key) for key in r["letters"]]


FILES[LETTERS] = Table(
    key="letter_id", at_least=467, ranked_by="letter_date",
    columns={
        "application_number":
            like("one or more NDA or BLA numbers", r"((?:^|; )(NDA|BLA|BL) \d{6}(/(Original \d+|S-\d+))?)+"),
        "application_type": one_of("NDA", "BLA", "Other"),
        "company_name": TEXT,
        "letter_date": DATE,
        "year": YEAR,
        "approval_status": one_of("Approved", "Unapproved"),
        "center": NOTE,
        "deficiencies": Many(REASON, optional=True),
        "pdf_file": like("the name of a PDF", r".+\.pdf"),
        "seal_url": LINK,
        "letter_type": NOTE,
        "letter_id": SLUG,
    },
    equal={
        "application_type":
            lambda d, r: {"NDA": "NDA", "BLA": "BLA", "BL": "BLA"}.get(r["application_number"].split()[0], "Other"),
        "year": lambda d, r: str(r["letter_date"].year),
        "seal_url": lambda d, r: f"{SEAL}/fda-crl-explorer" + (  # only the featured letters have a page
            f"/letter/{r['letter_id']}" if count(d[CRL]["featuredLetters"], id=r["letter_id"]) else ""
        ),
    },
    rules={
        "letter_id does not go with {application_number} and {letter_date}": lambda d, r: (
            r["letter_id"].startswith(f"{slug(re.split('[/;]', r['application_number'])[0])}-{r['letter_date']}")
        ),
        **not_after_update("letter_date", CRL),
    },
)
FILES[SHORTCOMINGS] = Table(
    key="slug", size=8, ranked_by="count",
    columns=same({
        "slug": REASON, **each(TEXT, "label shortLabel regulatoryBasis summary"), "qaChecklist": Many(TEXT),
        "count": COUNT, "sharePct": PERCENT, **each(COUNT, "blaCount ndaCount approvedCount unapprovedCount"),
    }) | {
        "topCompanies": (NAMED_COUNTS, named_counts("topCompanies")),
        "recentLetters": (Many(SLUG), lambda x: [y["id"] for y in x["recentLetters"]]),
    },
    equal={
        "count": lambda d, r: count(d[LETTERS], deficiencies=r["slug"]),
        "sharePct": lambda d, r: percent(count(d[LETTERS], deficiencies=r["slug"]), len(d[LETTERS])),
        "blaCount": lambda d, r: count(d[LETTERS], deficiencies=r["slug"], application_type="BLA"),
        "ndaCount": lambda d, r: count(d[LETTERS], deficiencies=r["slug"], application_type="NDA"),
        "approvedCount": lambda d, r: count(d[LETTERS], deficiencies=r["slug"], approval_status="Approved"),
        "unapprovedCount": lambda d, r: count(d[LETTERS], deficiencies=r["slug"], approval_status="Unapproved"),
        "recentLetters": lambda d, r: [y["letter_id"] for y in select(d[LETTERS], deficiencies=r["slug"])[:20]],
    },
)
FILES[SPONSORS] = Table(
    key="slug", size=40, ranked_by="totalCrls",
    columns=same({
        "slug": SLUG, "name": TEXT,
        **each(COUNT, "totalCrls blaCount ndaCount approvedCount unapprovedCount facilityOrCmcCount"),
        "deficiencyCounts": Counts(REASON),
    }) | {"letters": (Many(SLUG), lambda x: [y["id"] for y in x["letters"]])},
    equal={
        "totalCrls": lambda d, r: len(r["letters"]),
        "blaCount": lambda d, r: count(sponsor_letters(d, r), application_type="BLA"),
        "ndaCount": lambda d, r: count(sponsor_letters(d, r), application_type="NDA"),
        "approvedCount": lambda d, r: count(sponsor_letters(d, r), approval_status="Approved"),
        "unapprovedCount": lambda d, r: count(sponsor_letters(d, r), approval_status="Unapproved"),
        "facilityOrCmcCount": lambda d, r: count(sponsor_letters(d, r), deficiencies=QUALITY),
        "deficiencyCounts": lambda d, r: tally(reason for y in sponsor_letters(d, r) for reason in y["deficiencies"]),
    },
)
FILES[CRL] = Document(
    {
        "source": TEXT, "sourceUrl": LINK, "lastUpdated": DATE,
        **each(COUNT, "totalLetters approvedCount unapprovedCount blaCount ndaCount otherAppCount"),
        **each(COUNT, "anyFacilityOrCmcCount facilityOrCmcOnlyCount blaFacilityCount blaCmcCount blaClinicalCount"),
        "byYear": [{"year": YEAR, **each(COUNT, "count facilityOrCmc")}],
        "deficiencies": RowsOf(SHORTCOMINGS, {
            "topCompanies": Items({"name": TEXT, "slug": NOTE, "count": COUNT}, 12, "count"), "recentLetters": [LETTER],
        }),
        "topCompanies": RowsOf(SPONSORS, {"letters": [LETTER]}),
        "featuredLetters": Items(LETTER, 60, "dt"),
        "recentSamples": Items(LETTER, 35, "dt"),
    },
    equal={
        "totalLetters": lambda d: len(d[LETTERS]),
        "approvedCount": lambda d: count(d[LETTERS], approval_status="Approved"),
        "unapprovedCount": lambda d: count(d[LETTERS], approval_status="Unapproved"),
        "blaCount": lambda d: count(d[LETTERS], application_type="BLA"),
        "ndaCount": lambda d: count(d[LETTERS], application_type="NDA"),
        "otherAppCount": lambda d: count(d[LETTERS], application_type="Other"),
        "anyFacilityOrCmcCount": lambda d: count(d[LETTERS], deficiencies=QUALITY),
        "facilityOrCmcOnlyCount": lambda d: count(d[LETTERS], deficiencies=QUALITY) - sum(
            bool({"clinical-efficacy-safety", "nonclinical-toxicology"} & {*r["deficiencies"]})
            for r in select(d[LETTERS], deficiencies=QUALITY)
        ),
        "blaFacilityCount": lambda d: count(d[LETTERS], application_type="BLA", deficiencies="facility-inspections"),
        "blaCmcCount": lambda d: count(d[LETTERS], application_type="BLA", deficiencies="product-quality-cmc"),
        "blaClinicalCount":
            lambda d: count(d[LETTERS], application_type="BLA", deficiencies="clinical-efficacy-safety"),
        "byYear": lambda d: [
            {"year": year, "count": letters, "facilityOrCmc": count(d[LETTERS], year=year, deficiencies=QUALITY)}
            for year, letters in sorted(tally(r["year"] for r in d[LETTERS]).items())
        ][-11:],
        "deficiencies[].topCompanies[].count": lambda d, p, x: next(
            (r["deficiencyCounts"].get(p["slug"]) for r in d[SPONSORS] if r["slug"] == x["slug"]), x["count"]
        ),
        "deficiencies[].recentLetters[]": lambda d, p, x: letter(d, x),
        "topCompanies[].letters[]": lambda d, p, x: letter(d, x),
        "featuredLetters[]": letter,
        "recentSamples": lambda d: [
            x | {"id": r["letter_id"]} for x, r in zip(d[CRL]["recentSamples"], d[LETTERS], strict=False)
        ],
        "recentSamples[]": letter,
    },
)

# FDA drug master files.

DMF = "fda-dmf-summary.json"
DMF_TYPE = one_of("I", "II", "III", "IV", "V")
DMF_NUMBER = like("a six-digit DMF number", r"\d{6}")
DMF_FILE = {"d": DMF_NUMBER, "t": DMF_TYPE, "dt": DATE, "h": TEXT, "s": TEXT}
RECENT_DMFS = (Many(DMF_NUMBER), lambda x: [y["d"] for y in x["recentDmfs"]])

FILES["fda-dmf-top-holders.csv"] = Table(
    key="slug", size=40, ranked_by="activeCount",
    columns=same({"slug": SLUG, "name": TEXT, "activeCount": COUNT, "byType": Counts(DMF_TYPE)})
    | {"topSubjects": (NAMED_COUNTS, named_counts("topSubjects")), "recentDmfs": RECENT_DMFS},
    equal={"slug": lambda d, r: slug(r["name"]), "activeCount": lambda d, r: sum(r["byType"].values())},
)
FILES["fda-dmf-top-subjects.csv"] = Table(
    key="slug", size=50, ranked_by="activeCount",
    columns=same({
        "slug": SLUG, "name": TEXT, "activeCount": COUNT, "primaryType": DMF_TYPE, "byType": Counts(DMF_TYPE),
    }) | {"topHolders": (NAMED_COUNTS, named_counts("topHolders")), "recentDmfs": RECENT_DMFS},
    equal={
        "slug": lambda d, r: slug(r["name"]),
        "activeCount": lambda d, r: sum(r["byType"].values()),
        "primaryType": lambda d, r: max(r["byType"], key=r["byType"].get),
    },
)
FILES[DMF] = Document(
    {
        "source": TEXT, "sourceUrl": LINK, "quarter": like("a quarter such as Q3 2026", r"Q[1-4] 20\d\d"),
        "lastUpdated": DATE, **each(COUNT, "totalRecords activeCount inactiveCount"),
        "byTypeAll": {DMF_TYPE: COUNT}, "byTypeActive": {DMF_TYPE: COUNT},
        "byYearActive": [{"year": YEAR, "count": COUNT}],
        "topHolders": RowsOf(
            "fda-dmf-top-holders.csv",
            {"topSubjects": Items(NAME_COUNT, 6, "count"), "recentDmfs": Items(DMF_FILE, 10, "dt")},
        ),
        "topSubjects": RowsOf("fda-dmf-top-subjects.csv", {
            "topHolders": Items(NAME_COUNT, 8, "count", at_least=1), "recentDmfs": Items(DMF_FILE, 10, "dt"),
        }),
        "recentActiveSamples": Items(DMF_FILE, 40, "dt"),
    },
    equal={
        "totalRecords": lambda d: d[DMF]["activeCount"] + d[DMF]["inactiveCount"],
        "activeCount": lambda d: sum(d[DMF]["byTypeActive"].values()),
        "inactiveCount": lambda d: sum(d[DMF]["byTypeAll"].values()) - sum(d[DMF]["byTypeActive"].values()),
        "topHolders[].recentDmfs[].h": lambda d, p, x: p["name"],
    },
)

# FDA medical device establishments.

SITES, SITE_COUNTRIES = "fda-establishments-summary.json", "fda-establishments-countries.csv"
COUNTRY = like("a two-letter country or state code", r"[A-Z]{2}")
SITE = {
    "slug": SLUG, "kind": one_of("country", "us-state"), "code": COUNTRY, "name": TEXT,
    **each(COUNT, "totalListings manufacturers contractManufacturers contractSterilizers complaintEstablishments"),
}
SITE_TYPES = {  # the types that the country file has a column for
    "medical-device-manufacturers": "manufacturers", "contract-manufacturers": "contractManufacturers",
    "contract-sterilizers": "contractSterilizers", "complaint-file-establishments": "complaintEstablishments",
}
FILES[SITE_COUNTRIES] = Table(
    key="slug", size=15, ranked_by="totalListings",
    columns=same(SITE) | {"topProductCodes": (NAMED_COUNTS, named_counts("topProductCodes", "code"))},
    equal={"slug": lambda d, r: slug(r["name"]), "kind": lambda d, r: "country"},
)
FILES["fda-establishments-types.csv"] = Table(
    key="slug", size=8, ranked_by="count",
    columns=same({"slug": SLUG, **each(TEXT, "rawTerm label shortDescription"), "count": COUNT})
    | {"topCountries": (NAMED_COUNTS, named_counts("topCountries"))},
)
FILES[SITES] = Document(
    {
        "source": TEXT, "sourceUrl": LINK, "lastUpdated": DATE,
        **each(COUNT, "totalListings usListings internationalListings"),
        "establishmentTypes": RowsOf(
            "fda-establishments-types.csv", {"topCountries": Items({"code": COUNTRY, **NAME_COUNT}, 6, "count")}
        ),
        "countries": RowsOf(SITE_COUNTRIES, {"topProductCodes": Items(CODE_COUNT, 6, "count")}),
        "usStates": Items({**SITE, "topProductCodes": Items(CODE_COUNT, 6, "count")}, 15, "totalListings"),
        "topProductCodes": Items(CODE_COUNT, 20, "count"),
        "recentSamples": [{
            **each(like("an establishment number of 7 to 10 digits", r"\d{7,10}"), "registrationNumber feiNumber"),
            **each(TEXT, "facilityName ownerName city"), **each(COUNTRY, "stateCode countryCode"), "expiryYear": YEAR,
            "establishmentTypes": Many(TEXT), "productCodes": Many(PRODUCT_CODE),
            "proprietaryNames": Many(TEXT, optional=True),
        }],
    },
    equal={
        "totalListings": lambda d: d[SITES]["usListings"] + d[SITES]["internationalListings"],
        "usListings": lambda d: find(d[SITE_COUNTRIES], code="US")["totalListings"],
        "establishmentTypes[].topCountries[].count": lambda d, p, x: (
            find(d[SITE_COUNTRIES], code=x["code"])[SITE_TYPES[p["slug"]]] if p["slug"] in SITE_TYPES else x["count"]
        ),
    },
)

# FDA MAUDE device adverse events.

MAUDE, MAKERS = "fda-maude-summary.json", "fda-maude-top-manufacturers.csv"
EVENTS = each(COUNT, "total2025To2026 malfunctions injuries deaths")

FILES["fda-maude-top-problems.csv"] = Table(key="name", size=20, ranked_by="count", columns=same(NAME_COUNT))
FILES[MAKERS] = Table(
    key="slug", size=30, ranked_by="total2025To2026",
    columns=same({"slug": SLUG, **each(TEXT, "name queryTerm"), **EVENTS}) | {
        "topProductCodes": (NAMED_COUNTS, named_counts("topProductCodes", "code")),
        "topProblems": (NAMED_COUNTS, named_counts("topProblems")),
    },
    rules={
        "total2025To2026 is less than its {malfunctions} malfunctions, {injuries} injuries and {deaths} deaths":
            lambda d, r: r["total2025To2026"] >= r["malfunctions"] + r["injuries"] + r["deaths"],
    },
)
FILES[MAUDE] = Document(
    {
        **each(TEXT, "source window"), "sourceUrl": LINK, "lastUpdated": DATE,
        **each(COUNT, "totalHistoricalRecords total2025To2026 malfunctions2025To2026 injuries2025To2026"),
        **each(COUNT, "deaths2025To2026 other2025To2026"),
        "byYear": [{"year": YEAR, "count": COUNT}],
        "topSpecialties": Items(NAME_COUNT, 15, "count"),
        "topProblems": RowsOf("fda-maude-top-problems.csv"),
        "topProductCodes": Items({
            "code": PRODUCT_CODE, "deviceName": TEXT, "specialty": PANEL, **EVENTS,
            "topManufacturers": Items(NAME_COUNT, 5, "count", at_least=1), "topProblems": Items(NAME_COUNT, 5, "count"),
        }, 30, "total2025To2026"),
        "topManufacturers": RowsOf(MAKERS, {
            "topProductCodes": Items(CODE_COUNT, 5, "count", at_least=1), "topProblems": Items(NAME_COUNT, 5, "count"),
        }),
        "recentSamples": [{
            "reportNumber": like("a MAUDE report number", r"\d+-\d{4}-\d+|MW\d+"), "dateReceived": DATE,
            "eventType": one_of("Malfunction", "Injury", "Death", "Other"), "productCode": PRODUCT_CODE,
            "specialty": PANEL, "problems": Many(TEXT), **each(TEXT, "manufacturer brandName genericName summary"),
        }],
    },
    equal={
        "total2025To2026": lambda d: sum(x["count"] for x in d[MAUDE]["byYear"] if x["year"] in ("2025", "2026")),
        "other2025To2026": lambda d: d[MAUDE]["total2025To2026"] - sum(
            d[MAUDE][f"{kind}2025To2026"] for kind in ("malfunctions", "injuries", "deaths")
        ),
        "topProductCodes[].total2025To2026":
            lambda d, x: max(x["total2025To2026"], x["malfunctions"] + x["injuries"] + x["deaths"]),
    },
)

# FDA Orange Book.

RLDS, ORANGE = "fda-orange-book-featured-rlds.csv", "fda-orange-book-summary.json"
CLIFFS = "fda-orange-book-patent-cliff-2026-2032.csv"

FILES[RLDS] = Table(
    key="seal_url", size=120,
    columns={
        "trade_name": (TEXT, "tradeName"),
        "nda": (APPLICATION, "applNo"),
        "active_ingredient": (TEXT, "ingredient"),
        "applicant": (TEXT, "applicant"),
        "dosage_form": (TEXT, "dosageForm"),
        "route": (TEXT, "route"),
        "te_code": (like("a therapeutic equivalence code", r"[AB][A-Z]\d?", optional=True), "teCode"),
        "active_andas": (COUNT, "genericCount"),
        "earliest_patent": (ANY_DATE, "earliestPatentExpiry"),
        "latest_patent": (ANY_DATE, "latestPatentExpiry"),
        "latest_exclusivity": (ANY_DATE, "latestExclusivityExpiry"),
        "cliff_year": (COUNT, "cliffYear"),
        "seal_url": (LINK, lambda x: f"{SEAL}/fda-orange-book/drug/{x['slug']}"),
    },
    equal={
        "cliff_year": lambda d, r: later(r["latest_patent"], r["latest_exclusivity"]).year,
        "seal_url": lambda d, r: f"{SEAL}/fda-orange-book/drug/" + slug(  # one name if the two are the same
            *dict.fromkeys([slug(r["trade_name"]), slug(r["active_ingredient"].split(";")[0])])
        ),
    },
)
FILES[CLIFFS] = Table(
    key="cliff_year", size=7,
    columns={
        "cliff_year": (COUNT, "year"),
        "active_rx_rlds": (COUNT, "rldCount"),
        "expiring_patents": (COUNT, "patentExpiryCount"),
        "expiring_exclusivities": (COUNT, "exclusivityExpiryCount"),
        "notable_rlds": (Many(TEXT), lambda x: [y["tradeName"] for y in x["topDrugs"][:5]]),
    },
)


def exclusivity_category(d: dict, code: str) -> str:
    """The letters of a code such as I-913, if the file sums up that category."""
    letters = re.match(r"[A-Z]+\*?", code)[0]
    category = {"NDF": "NP", "NS": "NP"}.get(letters, letters)  # a new dosage form or strength is a new product
    return category if category in {x["code"] for x in d[ORANGE]["exclusivitySummaries"]} else "OTHER"


FILES[ORANGE] = Document(
    {
        "source": TEXT, "sourceUrl": LINK, "lastUpdated": DATE,
        "editionFilename": like("the name of an Orange Book edition", r"EOBZIP_20\d\d_\d\d\.zip"),
        **each(COUNT, "totalProducts activeRxProducts activeOtcProducts discontinuedProducts totalNdaCount"),
        **each(COUNT, "totalAndaCount totalRldCount totalPatentListings activePatentListings"),
        **each(COUNT, "totalExclusivityListings activeExclusivityListings"),
        "cliffYears": RowsOf(CLIFFS, {
            "topDrugs": [{"slug": SLUG, **each(TEXT, "tradeName ingredient applicant"), "latestExpiry": DATE}],
        }),
        "exclusivitySummaries": [{
            **each(TEXT, "code label statutoryTerm"), "slug": SLUG, **each(COUNT, "activeEntries distinctApplications"),
            "latestExpiry": DATE,
        }],
        "topApplicants": Items({"name": TEXT, **each(COUNT, "activeProducts rldCount")}, 25, "activeProducts"),
        "drugs": RowsOf(RLDS, {
            "slug": SLUG, "applType": one_of("N"), "strengths": Many(TEXT), "approvalDate": DATE,
            **each(FLAG, "rld rs"), "marketType": one_of("RX", "OTC"),
            "patents": [{
                "patentNo": like("a patent number", r"(RE)?\d{5,8}(\*PED)?"), "expireDate": DATE,
                **each(FLAG, "substance product"), "useCode": NOTE,
            }],
            "exclusivities": [{**each(TEXT, "code category"), "expireDate": DATE}],
        }),
    },
    equal={
        "totalProducts":
            lambda d: sum(d[ORANGE][f"{kind}Products"] for kind in ("activeRx", "activeOtc", "discontinued")),
        "cliffYears[].topDrugs[]": lambda d, p, x: [
            {
                **x, **copy(r, tradeName="trade_name", ingredient="active_ingredient", applicant="applicant"),
                "latestExpiry": later(r["latest_patent"], r["latest_exclusivity"]),
            }
            for r in [find(d[RLDS], seal_url=f"{SEAL}/fda-orange-book/drug/{x['slug']}", cliff_year=p["year"])]
        ][0],
        "drugs[].exclusivities[].category": lambda d, p, x: exclusivity_category(d, x["code"]),
        # The lists stop at 12 patents and 8 exclusivities, so a full list may lack the latest one.
        "drugs[].earliestPatentExpiry": lambda d, x: min((y["expireDate"] for y in x["patents"]), default=None),
        "drugs[].latestPatentExpiry": lambda d, x: (
            later(*(y["expireDate"] for y in x["patents"])) if len(x["patents"]) < 12 else x["latestPatentExpiry"]
        ),
        "drugs[].latestExclusivityExpiry": lambda d, x: (
            later(*(y["expireDate"] for y in x["exclusivities"]))
            if len(x["exclusivities"]) < 8 else x["latestExclusivityExpiry"]
        ),
    },
)

# FDA Purple Book.

BIOLOGICS, PURPLE = "fda-purple-book-featured-biologics.csv", "fda-purple-book-summary.json"
BIOSIMILARS = "fda-purple-book-biosimilar-groups.csv"


def licence(d: dict, column: str, otherwise: Any, **wanted):
    """A column of the featured licence that is wanted, or `otherwise` if it is not featured."""
    return next((x[column] for x in select(d[BIOLOGICS], **wanted)), otherwise)


def fits_licences(d: dict, r: dict, column: str, **wanted) -> bool:
    """One licence can cover two brands, such as Prolia and Xgeva, but the featured list names only one of them. So a
    brand has at least the licences listed under it, and at most those listed for the same substance."""
    brands = [
        x["ref_product_brand"] for x in select(d[BIOLOGICS], **wanted)
        if x["ref_product_brand"] and re.sub(r"-\w{4}$", "", x["proper_name"]) == r["reference_proper_name"]
    ]
    return brands.count(r["reference_brand_name"]) <= r[column] <= len(brands)


FILES[BIOLOGICS] = Table(
    key="slug", size=150, ranked_by="approval_date",
    columns={
        "slug": SLUG,
        "bla_number": APPLICATION,
        **each(TEXT, "proprietary_name proper_name applicant"),
        "center": one_of("CDER", "CBER"),
        "license_type": one_of("351(a)", "351(k) Biosimilar", "351(k) Interchangeable"),
        "interchangeable": FLAG,
        "approval_date": DATE,
        **each(ANY_DATE, "ref_exclusivity_expiry orphan_exclusivity_expiry"),
        "ref_product_brand": NOTE,
        **each(TEXT, "dosage_form route"),
        "seal_url": LINK,
    },
    equal={
        "interchangeable": lambda d, r: r["license_type"] == "351(k) Interchangeable",
        "seal_url": lambda d, r: f"{SEAL}/fda-purple-book/biologic/{r['slug']}",
    },
    rules={
        "slug does not go with {proprietary_name}, {proper_name} and {bla_number}": lambda d, r: (
            r["slug"].removesuffix(f"-{r['bla_number']}")
            == slug(r["proprietary_name"], r["proper_name"].split()[0])
        ),
        **not_after_update("approval_date", PURPLE),
        "ref_product_brand does not go with the licence {license_type}":
            lambda d, r: (r["ref_product_brand"] is None) == (r["license_type"] == "351(a)"),
        f"ref_product_brand is not a reference product in {BIOSIMILARS}":
            lambda d, r: r["ref_product_brand"] in (None, *(y["reference_brand_name"] for y in d[BIOSIMILARS])),
        "ref_exclusivity_expiry is before the approval on {approval_date}":
            lambda d, r: not r["ref_exclusivity_expiry"] or r["ref_exclusivity_expiry"] > r["approval_date"],
        "orphan_exclusivity_expiry is before the approval on {approval_date}":
            lambda d, r: not r["orphan_exclusivity_expiry"] or r["orphan_exclusivity_expiry"] > r["approval_date"],
    },
)
FILES[BIOSIMILARS] = Table(
    key="slug", size=23, ranked_by="biosimilar_count",
    columns={
        "slug": SLUG,
        **each(TEXT, "reference_brand_name reference_proper_name"),
        "reference_bla": APPLICATION,
        "reference_applicant": TEXT,
        "exclusivity_expiry": ANY_DATE,
        **each(COUNT, "biosimilar_count interchangeable_count"),
        "seal_url": LINK,
    },
    equal={
        "slug": lambda d, r: slug(r["reference_brand_name"], r["reference_proper_name"].split()[0]),
        "reference_bla":
            lambda d, r: licence(d, "bla_number", r["reference_bla"], proprietary_name=r["reference_brand_name"]),
        "reference_applicant":
            lambda d, r: licence(d, "applicant", r["reference_applicant"], bla_number=r["reference_bla"]),
        "exclusivity_expiry":
            lambda d, r: licence(d, "ref_exclusivity_expiry", r["exclusivity_expiry"], bla_number=r["reference_bla"]),
        "seal_url": lambda d, r: f"{SEAL}/fda-purple-book/biosimilars/{r['slug']}",
    },
    rules={
        f"reference_bla is not a licence for {{reference_proper_name}} in {BIOLOGICS}": lambda d, r: (
            licence(d, "proper_name", r["reference_proper_name"], bla_number=r["reference_bla"])
            == r["reference_proper_name"]
        ),
        f"biosimilar_count does not fit the licences for {{reference_proper_name}} in {BIOLOGICS}":
            lambda d, r: fits_licences(d, r, "biosimilar_count"),
        f"interchangeable_count does not fit the licences for {{reference_proper_name}} in {BIOLOGICS}":
            lambda d, r: fits_licences(d, r, "interchangeable_count", interchangeable=True),
        "interchangeable_count is more than the {biosimilar_count} biosimilars":
            lambda d, r: r["interchangeable_count"] <= r["biosimilar_count"],
    },
)
FILES[PURPLE] = Document(
    {
        **each(TEXT, "source releaseLabel"), **each(LINK, "sourceUrl explorerUrl"), "lastUpdated": DATE,
        **each(COUNT, "totalProductRows totalLicensedBlas biologics351aCount biosimilars351kCount"),
        **each(COUNT, "interchangeableCount cderCount cberCount activeRefExclusivityCount"),
        **each(COUNT, "activeOrphanExclusivityCount biosimilarGroupsCount"),
        "exclusivityCliffs": [{
            **each(COUNT, "year biologicCount orphanCount"),
            "topBiologics": [{"slug": SLUG, **each(TEXT, "proprietaryName properName applicant"), "expDate": DATE}],
        }],
        "topApplicants": Items({"name": TEXT, **each(COUNT, "licensedBlas biosimilars")}, 25, "licensedBlas"),
    },
    equal={
        "totalLicensedBlas": lambda d: d[PURPLE]["cderCount"] + d[PURPLE]["cberCount"],
        "biologics351aCount": lambda d: d[PURPLE]["totalLicensedBlas"] - d[PURPLE]["biosimilars351kCount"],
        "biosimilars351kCount": lambda d: len(d[BIOLOGICS]) - count(d[BIOLOGICS], license_type="351(a)"),
        "interchangeableCount": lambda d: count(d[BIOLOGICS], interchangeable=True),
        "biosimilarGroupsCount": lambda d: len(d[BIOSIMILARS]),
        "exclusivityCliffs[].topBiologics[]": lambda d, p, x: copy(
            find(d[BIOLOGICS], slug=x["slug"]), slug="slug", proprietaryName="proprietary_name",
            properName="proper_name", applicant="applicant", expDate="ref_exclusivity_expiry",
        ),
    },
)

# FDA premarket approvals.

PMA_PANELS, PMA_TRACKS = "fda-pma-specialty-panels-2024-2026.csv", "fda-pma-supplement-tracks-2024-2026.csv"
PMA = "fda-pma-summary.json"

FILES[PMA_PANELS] = Table(
    key="slug", size=19, ranked_by="decisions_2024_2026",
    columns={
        "slug": SLUG, "panel_name": PANEL,
        **each(COUNT, "decisions_2024_2026 original_pmas_2024_2026 median_review_days"),
        "top_applicant": TEXT, "seal_url": LINK,
    },
    equal={
        "slug": lambda d, r: slug(r["panel_name"]),
        "seal_url": lambda d, r: f"{SEAL}/fda-pma-explorer/panel/{r['slug']}",
    },
    rules={
        "original_pmas_2024_2026 is more than all {decisions_2024_2026} decisions":
            lambda d, r: r["original_pmas_2024_2026"] <= r["decisions_2024_2026"],
    },
)
FILES[PMA_TRACKS] = Table(
    key="slug", size=7,
    columns={
        "slug": (SLUG, "slug"),
        "track_label": (TEXT, "label"),
        "decisions_2024_2026": (COUNT, "count2024To2026"),
        "median_review_days": (COUNT, "medianReviewDays"),
        "statutory_clock": (TEXT, "statutoryClock"),
        "use_case": (TEXT, "useCase"),
        "seal_url": LINK,
    },
    equal={"seal_url": lambda d, r: f"{SEAL}/fda-pma-explorer/supplement/{r['slug']}"},
)
FILES[PMA] = Document(
    {
        **each(TEXT, "source window"), **each(LINK, "sourceUrl explorerUrl liveApiUrl"), "lastUpdated": DATE,
        **each(COUNT, "totalHistoricalRecords total2024To2026 originalPmas2024To2026 overallMedianReviewDays"),
        "originalMedianReviewDays": COUNT,
        "supplementTracks": RowsOf(PMA_TRACKS, {"rawTerm": NOTE}),
        "topApplicants": Items(NAME_COUNT, 25, "count"),
    },
    equal={
        "total2024To2026": lambda d: total(d[PMA_TRACKS], "decisions_2024_2026"),
        "originalPmas2024To2026": lambda d: find(d[PMA_TRACKS], slug="original-pma")["decisions_2024_2026"],
        "originalMedianReviewDays": lambda d: find(d[PMA_TRACKS], slug="original-pma")["median_review_days"],
    },
)

# FDA device classification.

CLASS_PANELS, CLASS_CODES = "fda-device-classification-panels.csv", "fda-device-classification-featured-codes.csv"
CLASSES = "fda-device-classification-summary.json"

FILES[CLASS_PANELS] = Table(
    key="panel_name", size=19, ranked_by="total_codes",
    columns={
        "panel_name": (PANEL, "name"),
        "cfr_part": (like("a CFR part such as 21 CFR Part 876", r"21 CFR Part 8\d\d"), "cfrPart"),
        "total_codes": (COUNT, "totalCodes"),
        "class_1": (COUNT, "class1Count"),
        "class_2": (COUNT, "class2Count"),
        "class_3": (COUNT, "class3Count"),
        "exempt_510k": (COUNT, "exempt510kCount"),
        "gmp_exempt": (COUNT, "gmpExemptCount"),
        "implant": (COUNT, "implantCount"),
        "life_sustaining": (COUNT, "lifeSustainCount"),
        "seal_url": (LINK, lambda x: f"{SEAL}/fda-device-classification/panel/{x['slug']}"),
    },
    equal={"seal_url": lambda d, r: f"{SEAL}/fda-device-classification/panel/{slug(r['panel_name'])}"},
    rules={
        "total_codes is less than its classes, {class_1}, {class_2} and {class_3}":
            lambda d, r: r["total_codes"] >= r["class_1"] + r["class_2"] + r["class_3"],
    },
)
FILES[CLASS_CODES] = Table(
    key="product_code", size=80,
    columns={
        "product_code": (PRODUCT_CODE, "productCode"),
        "device_name": (TEXT, "deviceName"),
        "specialty_panel": (PANEL, "medicalSpecialty"),
        "device_class": (DEVICE_CLASS, "deviceClass"),
        "cfr_regulation": (REGULATION, "regulationNumber"),
        "submission_pathway": (TEXT, "submissionType"),
        "gmp_exempt": (FLAG, "gmpExempt"),
        "implant": (FLAG, "implant"),
        "life_sustaining": (FLAG, "lifeSustain"),
        "linked_510ks": (COUNT, "kNumberCount"),
        "seal_url": (LINK, lambda x: f"{SEAL}/fda-device-classification/code/{x['slug']}"),
    },
    equal={"seal_url": lambda d, r: f"{SEAL}/fda-device-classification/code/{slug(r['product_code'])}"},
    rules={
        "cfr_regulation is not in the CFR part of {specialty_panel}": lambda d, r: (
            not r["cfr_regulation"] or r["cfr_regulation"].split(".")[0]
            == find(d[CLASS_PANELS], panel_name=r["specialty_panel"])["cfr_part"].split()[-1]
        ),
    },
)
FILES[CLASSES] = Document(
    {
        "source": TEXT, "sourceUrl": LINK, "lastUpdated": DATE,
        **each(COUNT, "totalProductCodes class1Count class2Count class3Count unclassifiedCount gmpExemptCount"),
        **each(COUNT, "exempt510kCount implantCount lifeSustainCount"),
        "submissionTypeCounts": Items({"label": TEXT, "count": COUNT}, 8, "count"),
        "panels": RowsOf(CLASS_PANELS, {"slug": SLUG, "topCodes": [{
            "productCode": PRODUCT_CODE, "deviceName": TEXT, "deviceClass": DEVICE_CLASS,
            "regulationNumber": REGULATION,
        }]}),
        "featuredCodes": RowsOf(CLASS_CODES, {
            "slug": SLUG, "panelSlug": PANEL_SLUG, "thirdPartyEligible": FLAG, "definition": NOTE, "pmaCount": COUNT,
            "recentKNumbers": Many(like("a 510(k) number", r"(K|DEN|BK)\d{6}"), optional=True),
        }),
    },
    equal={
        "totalProductCodes": lambda d: total(d[CLASSES]["submissionTypeCounts"], "count"),
        "unclassifiedCount": lambda d: (
            d[CLASSES]["totalProductCodes"] - sum(d[CLASSES][f"class{number}Count"] for number in (1, 2, 3))
        ),
        "featuredCodes[].panelSlug": lambda d, x: slug(x["medicalSpecialty"]),
    },
)

# FDA 510(k) clearances.

K_PANELS, K_CODES = "fda-510k-specialty-panels-2024-2026.csv", "fda-510k-top-50-product-codes-2024-2026.csv"
CLEARED = "fda-510k-benchmarks-2024-2026.json"
CLEARANCE = {
    "kNumber": like("a 510(k) number", r"(K|DEN|BK)\d{6}"), "productCode": PRODUCT_CODE, "panel": PANEL,
    **each(TEXT, "deviceName applicant clearanceType country"), "state": NOTE,
    **each(DATE, "decisionDate dateReceived"), "reviewDays": COUNT,
}


def review_days(d: Data, p: dict, x: dict) -> int:
    return (day(x["decisionDate"]) - day(x["dateReceived"])).days


FILES[K_PANELS] = Table(
    key="slug", size=19, ranked_by="clearances_2024_2026",
    columns={
        "slug": (SLUG, "slug"),
        "panel_name": (PANEL, "name"),
        "clearances_2024_2026": (COUNT, "total2024To2026"),
        "median_review_days": (COUNT, "medianReviewDays"),
        "avg_review_days": (COUNT, "avgReviewDays"),
        "sampled_count": (COUNT, "sampledCount"),
        "top_codes": (NAMED_COUNTS, named_counts("topCodes", "code")),
        "top_applicants": (NAMED_COUNTS, named_counts("topApplicants")),
        "seal_url": LINK,
    },
    equal={
        "slug": lambda d, r: slug(r["panel_name"]),
        "seal_url": lambda d, r: f"{SEAL}/fda-510k-explorer/panel/{r['slug']}",
    },
    rules={
        "sampled_count is more than all {clearances_2024_2026} clearances":
            lambda d, r: r["sampled_count"] <= r["clearances_2024_2026"],
    },
)
FILES[K_CODES] = Table(
    key="product_code", size=50, ranked_by="clearances_2024_2026",
    columns={
        "product_code": (PRODUCT_CODE, "code"),
        "device_name": (TEXT, "deviceName"),
        "medical_specialty": (PANEL, "medicalSpecialty"),
        "device_class": (DEVICE_CLASS, "deviceClass"),
        "regulation_number": (
            like("a regulation such as 21 CFR 892.2050", r"21 CFR 8\d\d\.\d{4}", optional=True),
            lambda x: x["regulationNumber"] and f"21 CFR {x['regulationNumber']}" or None,
        ),
        "gmp_exempt": (FLAG, "gmpExempt"),
        "life_sustaining": (FLAG, "lifeSustainSupport"),
        "clearances_2024_2026": (COUNT, "total2024To2026"),
        "median_review_days": (COUNT, "medianReviewDays"),
        "seal_url": (LINK, lambda x: f"{SEAL}/fda-510k-explorer/code/{x['slug']}"),
    },
    equal={"seal_url": lambda d, r: f"{SEAL}/fda-510k-explorer/code/{slug(r['product_code'])}"},
)
FILES[CLEARED] = Document(
    {
        **each(TEXT, "source window"), "sourceUrl": LINK, "lastUpdated": DATE,
        **each(COUNT, "total2024To2026 overallMedianReviewDays"), "yearlyTotals": {YEAR: COUNT},
        "panels": RowsOf(K_PANELS, {
            "topCodes": Items(CODE_COUNT, 6, "count"), "topApplicants": Items(NAME_COUNT, 6, "count"),
            "recentSamples": [CLEARANCE],
        }),
        "productCodes": RowsOf(K_CODES, {
            "slug": SLUG, "panelSlug": PANEL_SLUG, "regulationNumber": REGULATION, "recentSamples": [CLEARANCE],
        }),
        "topApplicants": Items({"name": TEXT, "total2024To2026": COUNT}, 40, "total2024To2026"),
    },
    equal={
        "total2024To2026": lambda d: sum(d[CLEARED]["yearlyTotals"][year] for year in ("2024", "2025", "2026")),
        "panels[].topCodes[].count": lambda d, p, x: min(  # at most all clearances with this code
            x["count"], *(r["clearances_2024_2026"] for r in d[K_CODES] if r["product_code"] == x["code"]), 10**9
        ),
        "panels[].recentSamples[].reviewDays": review_days,
        "panels[].recentSamples[].panel": lambda d, p, x: p["name"],
        "productCodes[].panelSlug": lambda d, x: slug(x["medicalSpecialty"]),
        "productCodes[].recentSamples[].reviewDays": review_days,
        "productCodes[].recentSamples[].productCode": lambda d, p, x: p["code"],
    },
)

# FDA drug shortages. A presentation can repeat an NDC, because FDA lists it once for each reason.

SHORTAGES, SHORTAGES_JSON = "fda-drug-shortages.csv", "fda-drug-shortages.json"
SHORTAGE_STATUSES = ("Current", "Resolved", "To Be Discontinued")  # a drug has the first that a presentation has
SHORTAGE_STATUS = one_of(*SHORTAGE_STATUSES)

FILES[SHORTAGES] = Table(
    key="generic_name", at_least=150,
    columns={
        "generic_name": (TEXT, "genericName"),
        "status": (SHORTAGE_STATUS, "status"),
        "eligible_503b": (FLAG, "eligible503b"),
        "is_sterile_injectable": (FLAG, "isInjectable"),
        "dosage_forms": (Many(TEXT, optional=True), "dosageForms"),
        "categories": (Many(TEXT), "categories"),
        "active_ndcs": (COUNT, "currentNdcCount"),
        "total_ndcs": (COUNT, "ndcCount"),
        "initial_posted": (DATE, "initialPosted"),
        "last_updated": (DATE, "lastUpdated"),
        "manufacturers": (Many(TEXT), "manufacturers"),
        "seal_url": (
            LINK, lambda x: f"{SEAL}/fda-drug-shortages" + (f"/drug/{x['slug']}" if x["status"] == "Current" else ""),
        ),
    },
    equal={"eligible_503b": lambda d, r: r["status"] == "Current"},
    rules={
        "active_ndcs is more than all {total_ndcs} NDCs": lambda d, r: r["active_ndcs"] <= r["total_ndcs"],
        "active_ndcs does not go with the status {status}":
            lambda d, r: (r["active_ndcs"] > 0) == (r["status"] == "Current"),
        "last_updated is before the first posting on {initial_posted}":
            lambda d, r: r["last_updated"] >= r["initial_posted"],
        **not_after_update("last_updated", SHORTAGES_JSON),
    },
)
FILES[SHORTAGES_JSON] = Document(
    {
        "source": TEXT, "sourceUrl": LINK, "lastUpdated": DATE,
        **each(COUNT, "totalNdcs totalDrugs currentDrugsCount resolvedDrugsCount discontinuedDrugsCount"),
        "injectableCurrentCount": COUNT,
        "byCategory": [{
            "slug": SLUG, "name": TEXT, **each(COUNT, "totalDrugs currentDrugs injectableDrugs totalNdcs"),
        }],
        "drugs": RowsOf(SHORTAGES, {
            "slug": SLUG, "shortageReasons": Many(TEXT, optional=True),
            "presentations": [{
                "ndc": like("an NDC such as 0409-4856-05", r"\d{4}-\d{4}-\d\d|\d{5}-(\d{3}-\d\d|\d{4}-\d{1,2})"),
                **each(TEXT, "company presentation"), "status": SHORTAGE_STATUS, "updateDate": DATE,
                **each(TEXT, "availability? reason? relatedInfo?"),
            }],
        }),
    },
    equal={
        "totalDrugs": lambda d: len(d[SHORTAGES]),
        "totalNdcs": lambda d: total(d[SHORTAGES], "total_ndcs"),
        "currentDrugsCount": lambda d: count(d[SHORTAGES], status="Current"),
        "resolvedDrugsCount": lambda d: count(d[SHORTAGES], status="Resolved"),
        "discontinuedDrugsCount": lambda d: count(d[SHORTAGES], status="To Be Discontinued"),
        "injectableCurrentCount": lambda d: count(d[SHORTAGES], status="Current", is_sterile_injectable=True),
        "byCategory": lambda d: sorted(
            (
                {
                    "slug": slug(name), "name": name, "totalDrugs": len(drugs),
                    "currentDrugs": count(drugs, status="Current"),
                    "injectableDrugs": count(drugs, is_sterile_injectable=True),
                    "totalNdcs": total(drugs, "total_ndcs"),
                }
                for name in {name for r in d[SHORTAGES] for name in r["categories"]}
                for drugs in [select(d[SHORTAGES], categories=name)] if len(drugs) >= 3
            ),
            key=lambda x: (-x["currentDrugs"], -x["totalNdcs"], x["name"]),
        ),
        "drugs[].slug": lambda d, x: slug(x["genericName"])[:72],
        "drugs[].status":
            lambda d, x: min((y["status"] for y in x["presentations"]), key=SHORTAGE_STATUSES.index),
        "drugs[].manufacturers": lambda d, x: sorted({y["company"] for y in x["presentations"]}),
        "drugs[].shortageReasons": lambda d, x: sorted({y["reason"] for y in x["presentations"] if "reason" in y}),
        "drugs[].lastUpdated": lambda d, x: max(y["updateDate"] for y in x["presentations"]),
        "drugs[].ndcCount": lambda d, x: len(x["presentations"]),
        "drugs[].currentNdcCount": lambda d, x: count(x["presentations"], status="Current"),
    },
)

# FDA guidance documents.

GUIDANCE, GUIDANCE_JSON = "fda-guidance-documents.csv", "fda-guidance-documents.json"
FDA_CENTER = one_of("CDER", "CBER", "CDRH", "OCP", "OCE", "OII")

FILES[GUIDANCE] = Table(
    key="fda_url", at_least=1851, ranked_by="issued",
    columns={
        "issued": (ANY_DATE, "issued"),
        "title": (TEXT, "title"),
        "centers": (Many(FDA_CENTER), "centers"),
        "status": (one_of("Final", "Draft"), "status"),
        "open_for_comment": (FLAG, "openForComment"),
        "comment_close": (ANY_DATE, "commentClose"),
        "docket": (
            like("a docket number such as FDA-2018-D-3324", r"FDA-\d{4}-[A-Z]-\d{4,5}|\d{4}D-\d{4}", optional=True),
            "docket",
        ),
        "topics": (Many(one_of(
            "biologics-cell-gene-therapy", "medical-devices-qmsr", "cmc-quality-submissions",
            "combination-products-labeling", "inspections-enforcement", "clinical-trials-gcp", "cgmp-manufacturing",
            "laboratory-qc-stability", "sterile-compounding-503b", "data-integrity-csv-ai",
        )), "topics"),
        "fda_url": (LINK, "fdaUrl"),
        "pdf_url": (
            like("the link of an FDA PDF", r"https://www\.fda\.gov/media/\d+/download", optional=True), "pdfUrl",
        ),
    },
    equal={
        "open_for_comment": lambda d, r:
            r["comment_close"] is not None and r["comment_close"] >= day(d[GUIDANCE_JSON]["lastUpdated"]),
    },
    rules={
        **not_after_update("issued", GUIDANCE_JSON),
        "title does not fit {fda_url}": lambda d, r: fits_link(r["title"], r["fda_url"]),
    },
)
FILES[GUIDANCE_JSON] = Document(
    {
        "source": TEXT, "sourceUrl": LINK, "lastUpdated": DATE,
        **each(COUNT, "total finalCount draftCount openCommentCount"),
        "byCenter": {FDA_CENTER: COUNT}, "documents": RowsOf(GUIDANCE),
    },
    equal={
        "total": lambda d: len(d[GUIDANCE]),
        "finalCount": lambda d: count(d[GUIDANCE], status="Final"),
        "draftCount": lambda d: count(d[GUIDANCE], status="Draft"),
        "openCommentCount": lambda d: count(d[GUIDANCE], open_for_comment=True),
        "byCenter": lambda d: tally(center for r in d[GUIDANCE] for center in r["centers"]),
    },
)

# FDA Form 483 citations.

CITED, CITED_JSON = "fda-form-483-citations.csv", "fda-form-483-citations.json"


def inspections(d: Data, area: str) -> dict:
    return find(d[CITED_JSON]["programAreas"], area=area)


FILES[CITED] = Table(
    key="reference", at_least=273, ranked_by="total",
    columns={
        "reference": (like("a regulation such as 21 CFR 820.100(a)", r"21 CFR \d+\.\d+(\([a-z0-9]+\))*"), "reference"),
        "area": (one_of("Drugs", "Devices"), "area"),
        "short_description": (TEXT, "shortDescription"),
        "fy2023": (COUNT, "fy2023"),
        "fy2024": (COUNT, "fy2024"),
        "fy2025_or_latest": (COUNT, "fy2025OrLatest"),
        "total": (COUNT, "total"),
        "rate_per_100_fy2025": (RATE, "ratePer100Fy2025"),
        "seal_explorer_url": (LINK, "sealExplorerUrl"),
    },
    equal={
        "total": lambda d, r: r["fy2023"] + r["fy2024"] + r["fy2025_or_latest"],
        "rate_per_100_fy2025":
            lambda d, r: percent(r["fy2025_or_latest"], inspections(d, r["area"])["fy2025"], places=1),
        "seal_explorer_url": lambda d, r: f"{SEAL}/fda-483-explorer/{slug(r['reference'])}",
    },
)
FILES[CITED_JSON] = Document(
    {
        "source": TEXT, **each(LINK, "canonicalUrl reportUrl"), "totalCitations": COUNT,
        "programAreas": [{"area": TEXT, **each(COUNT, "fy2023 fy2024 fy2025")}],
        "citations": RowsOf(CITED, {"markdownUrl": LINK}),
    },
    equal={
        "totalCitations": lambda d: len(d[CITED]),
        "citations[].markdownUrl": lambda d, x: f"{x['sealExplorerUrl']}.md",
    },
)

# FDA warning letters.

WARNINGS, WARNINGS_JSON = "fda-warning-letters-2021-2026.csv", "fda-warning-letters-2021-2026.json"
WARNING_AREA = one_of("Drugs", "Devices", "Biologics", "Compounding", "Clinical")


def same_kind_above(d: dict, r: dict) -> dict:
    """The nearest letter above that has the same area and subject, or the letter itself if there is none."""
    above = reversed(d[WARNINGS][:r.number - 2])  # row 2 of the file is the first letter
    return next((x for x in above if (x["area"], x["subject"]) == (r["area"], r["subject"])), r)


FILES[WARNINGS] = Table(
    key="fda_url", at_least=1609, ranked_by="issued",
    columns={
        "issued": (DATE, "issued"),
        "posted": (DATE, "posted"),
        "company": (TEXT, "company"),
        "area": (WARNING_AREA, "area"),
        "office": (like("the name of an FDA office", r".*(Center|Office|Division|Operations).*"), "office"),
        "subject": (TEXT, "subject"),
        "topics": (Many(one_of(
            "cgmp-finished-drugs", "cgmp-api", "medical-devices-qsr-qmsr", "biologics-cber-hctp",
            "compounding-503a-503b", "clinical-trials-bimo", "record-refusal-data-integrity",
            "unapproved-telehealth-otc",
        ), separator=";", optional=True), "topics"),
        "has_response": (FLAG, "hasResponse"),
        "has_closeout": (FLAG, "hasCloseout"),
        "fda_url": (LINK, "fdaUrl"),
        "seal_brief_url": (LINK, "sealBriefUrl"),
    },
    equal={"seal_brief_url": lambda d, r: f"{SEAL}/fda-warning-letters/letter/{last(r['fda_url'])}"},
    rules={
        "posted is before the letter was issued on {issued}": lambda d, r: r["posted"] >= r["issued"],
        **not_after_update("posted", WARNINGS_JSON),
        "company does not fit {fda_url}": lambda d, r: fits_link(r["company"], r["fda_url"]),
        "topics differs from the last letter above with the area {area} and the subject {subject}":
            lambda d, r: r["topics"] == same_kind_above(d, r)["topics"],
        "issued is not the date in {fda_url}":
            lambda d, r: not re.search(r"-\d{8}$", r["fda_url"]) or r["fda_url"].endswith(f"{r['issued']:%m%d%Y}"),
    },
)
FILES[WARNINGS_JSON] = Document(
    {
        **each(TEXT, "source window"), **each(LINK, "sourceUrl canonicalUrl"), "lastUpdated": DATE,
        **each(COUNT, "total withResponse withCloseout"), "byArea": {WARNING_AREA: COUNT}, "byYear": {YEAR: COUNT},
        "letters": RowsOf(WARNINGS),
    },
    equal={
        "window": lambda d: " to ".join(years(d[WARNINGS], "issued")),
        "total": lambda d: len(d[WARNINGS]),
        "withResponse": lambda d: count(d[WARNINGS], has_response=True),
        "withCloseout": lambda d: count(d[WARNINGS], has_closeout=True),
        "byArea": lambda d: tally(r["area"] for r in d[WARNINGS]),
        "byYear": lambda d: tally(str(r["issued"].year) for r in d[WARNINGS]),
    },
)

# FDA 503B outsourcing facilities. FDA writes dates as M/D/YYYY, and N/A where nothing applies.

FACILITIES, FACILITIES_JSON = "fda-503b-outsourcing-facilities.csv", "fda-503b-outsourcing-facilities.json"
YES_NO = one_of("Yes", "No", "N/A")
US_DATE, NOT_INSPECTED = Day("m/d/yyyy"), "Not yet inspected"

FILES[FACILITIES] = Table(
    key="seal_profile_url", at_least=50,
    columns={
        "facility_name": (TEXT, "name"),
        "city": (NOTE, "city"),
        "state_code": (like("a two-letter state code", r"[A-Z]{2}", optional=True), "stateCode"),
        "state_name": (NOTE, "stateName"),
        "initial_registration": (US_DATE, "initialRegistration"),
        "most_recent_registration": (US_DATE, "mostRecentRegistration"),
        "last_inspection": (Day("m/d/yyyy", phrase=NOT_INSPECTED), "lastInspection"),
        "form_483_issued": (YES_NO, "form483Issued"),
        "recall_conducted": (YES_NO, "recallConducted"),
        "inspection_action": (like("an inspection outcome, or N/A", r"N/A|.{4,}"), "inspectionAction"),
        "sterile_from_bulk": (one_of("Yes", "No"), "sterileFromBulk"),
        "seal_profile_url": (LINK, "sealProfileUrl"),
    },
    equal={
        "seal_profile_url": lambda d, r: (
            f"{SEAL}/fda-503b-directory/facility/{slug(r['facility_name'], r['city'], r['state_code'])}"
        ),
    },
    rules={
        "facility_name has a telephone number in its row": lambda d, r: not re.search(
            r"(?<!\d)(\(\d{3}\) ?|\d{3}[-. ])\d{3}[-. ]\d{4}(?!\d)", " | ".join(map(str, r.values()))
        ),
        "state_name is not the only name for {state_code}":
            lambda d, r: count(d[FACILITIES], state_code=r["state_code"])
            == count(d[FACILITIES], state_code=r["state_code"], state_name=r["state_name"]),
        "most_recent_registration is before the first registration on {initial_registration}":
            lambda d, r: r["most_recent_registration"] >= r["initial_registration"],
        **not_after_update("most_recent_registration", FACILITIES_JSON, "downloaded"),
        "last_inspection does not go with {form_483_issued}, {recall_conducted} and {inspection_action}":
            lambda d, r: r["last_inspection"] != NOT_INSPECTED
            or {r["form_483_issued"], r["recall_conducted"], r["inspection_action"]} == {"N/A"},
        "inspection_action is missing for a facility with a Form 483":
            lambda d, r: r["form_483_issued"] != "Yes" or r["inspection_action"] != "N/A",
    },
)
FILES[FACILITIES_JSON] = Document(
    {
        **each(TEXT, "source privacyNote dataQualityNote"), **each(LINK, "sourceUrl canonicalUrl"),
        "downloaded": DATE, **each(COUNT, "total statesCount"), "facilities": RowsOf(FACILITIES),
    },
    equal={
        "total": lambda d: len(d[FACILITIES]),
        "statesCount": lambda d: len({r["state_code"] for r in d[FACILITIES]} - {None}),
    },
)

# openFDA recalls. FDA keeps a record of each recalled product. A record can match several causes, so the causes
# add up to more than all records.

CAUSES, CAUSES_JSON = "openfda-recall-causes-2023-2026.csv", "openfda-recall-causes-2023-2026.json"
FIRMS, FIRMS_JSON = "openfda-top-recalling-firms-2023-2026.csv", "openfda-top-recalling-firms-2023-2026.json"
AREA = one_of("Drugs", "Devices")


def class_sum(d: Data, r: dict) -> int:
    return r["class_i"] + r["class_ii"] + r["class_iii"]


def recall_records(d: Data, kind: str) -> int:
    return sum(year[kind] for years in d[CAUSES_JSON]["totals"].values() for year in years.values())


FILES[CAUSES] = Table(
    key="slug", size=16, ranked_by="total_recalls",
    columns={
        "slug": (SLUG, "slug"),
        "root_cause": (TEXT, "name"),
        "area": (AREA, "area"),
        "total_recalls": (COUNT, "total"),
        "class_i": (COUNT, "classI"),
        "class_ii": (COUNT, "classII"),
        "class_iii": (COUNT, "classIII"),
        "linked_cfr_slug": (SLUG, "linkedCfrSlug"),
        "seal_explorer_url": (LINK, "sealExplorerUrl"),
    },
    equal={
        "area": lambda d, r: {slug(y["reference"]): y["area"] for y in d[CITED]}.get(r["linked_cfr_slug"], r["area"]),
        "total_recalls": class_sum,
        "seal_explorer_url": lambda d, r: f"{SEAL}/fda-recall-explorer/{r['slug']}",
    },
    rules={
        f"linked_cfr_slug is not a citation in {CITED}":
            lambda d, r: r["linked_cfr_slug"] in {slug(y["reference"]) for y in d[CITED]},
    },
)
FILES[CAUSES_JSON] = Document(
    {
        **each(TEXT, "source window methodologyNote"), "canonicalUrl": LINK, "lastUpdated": DATE,
        **each(COUNT, "totalUniqueRecalls totalCategoryMatches"),
        "totals": {AREA: {YEAR: each(COUNT, "classI classII classIII total")}}, "causes": RowsOf(CAUSES),
    },
    equal={
        "totals": lambda d: {
            area: {year: {**x, "total": x["classI"] + x["classII"] + x["classIII"]} for year, x in years.items()}
            for area, years in d[CAUSES_JSON]["totals"].items()
        },
        "totalUniqueRecalls": lambda d: recall_records(d, "total"),
        "totalCategoryMatches": lambda d: total(d[CAUSES], "total_recalls"),
    },
)
FILES[FIRMS] = Table(
    key="seal_profile_url", size=200,
    columns={
        "firm_name": (TEXT, "name"),
        "area": (AREA, "area"),
        "state": (like("a state code, a country or N/A", r"[A-Z]{2}|[A-Z][a-z]+|N/A"), "state"),
        "total_recalls": (COUNT, "total"),
        "class_i": (COUNT, "classI"),
        "class_ii": (COUNT, "classII"),
        "class_iii": (COUNT, "classIII"),
        "latest_date": (Day("yyyymmdd"), "latestDate"),
        "seal_profile_url": (LINK, "sealProfileUrl"),
    },
    equal={
        "total_recalls": class_sum,
        "seal_profile_url": lambda d, r: (
            f"{SEAL}/fda-recall-explorer/firm/{slug(r['firm_name'])[:72]}-{r['area'].lower().removesuffix('s')}"
        ),
    },
    rules=not_after_update("latest_date", FIRMS_JSON),
)
FILES[FIRMS_JSON] = Document(
    {
        **each(TEXT, "source window"), "sourceUrl": LINK, "lastUpdated": DATE, "totalFirms": COUNT,
        "firms": RowsOf(FIRMS),
    },
    equal={"totalFirms": lambda d: len(d[FIRMS])},
)

# Regulations: the QMSR crosswalk, EU MDR rules, EU GMP annexes, clauses and glossary.

CROSSWALK, MDR = "qmsr-iso13485-crosswalk.csv", "eu-mdr-2017-745-annex-viii-rules.csv"
ANNEXES = "eu-gmp-annex-11-draft-annex-22-crosswalk.csv"
CLAUSES, GLOSSARY = "gxp-regulatory-clauses.csv", "gxp-regulatory-glossary.csv"
MDR_GROUPS = {
    "Non-invasive (Rules 1 to 4)": (1, 4), "Invasive (Rules 5 to 8)": (5, 8),
    "Active & Software (Rules 9 to 13)": (9, 13), "Special Rules (Rules 14 to 22)": (14, 22),
}



def covers(row: dict, clause: str) -> bool:
    """Whether a crosswalk row names this ISO 13485 clause, alone or in a range such as 7.4.1 to 7.4.3."""
    at = [int(number) for number in clause.split(".")]
    ranges = re.findall(r"(\d+(?:\.\d+)+)(?: to (\d+(?:\.\d+)+))?", row["iso_13485_clause"])
    ends = [[[int(number) for number in end.split(".")] for end in (first, to or first)] for first, to in ranges]
    return any(first <= at and at[:len(to)] <= to for first, to in ends)


FILES[CROSSWALK] = Table(
    key="legacy_21_cfr_820", size=22,
    columns={
        "legacy_21_cfr_820": (like("a section of 21 CFR 820", r"21 CFR 820\.\d+.*"), "legacyCfr"),
        "legacy_title": (TEXT, "legacyTitle"),
        "iso_13485_clause": (TEXT, "isoClause"),
        "change_impact": (one_of("aligned", "moderate", "major"), "changeImpact"),
        "fy2026_qmsr_citations": (COUNT, "fy2026QmsrCitations"),
        "what_changed": (TEXT, "whatChanged"),
        "seal_guide_url": (LINK, "sealGuideUrl"),
    },
    rules={
        "fy2026_qmsr_citations is less than the enforcement summary gives for {iso_13485_clause}": lambda d, r: (
            r["fy2026_qmsr_citations"]
            >= sum(x["total"] for x in d[REPORT]["topQmsr"] if covers(r, x["reference"].split()[-1]))
        ),
    },
)
FILES["qmsr-iso13485-crosswalk.json"] = Document({"source": TEXT, "canonicalUrl": LINK, "rows": RowsOf(CROSSWALK)})
FILES[MDR] = Table(
    key="rule_number", size=22,
    columns={
        "rule_number": COUNT,
        "group": one_of(*MDR_GROUPS),
        "title": TEXT,
        "possible_classes": Many(one_of(*(f"Class {name}" for name in ("I", "Is", "Im", "Ir", "IIa", "IIb", "III")))),
        **each(TEXT, "mdcg_reference summary"),
        "seal_url": LINK,
    },
    equal={"rule_number": lambda d, r: r.number - 1},
    rules={
        "group does not include rule {rule_number}":
            lambda d, r: MDR_GROUPS[r["group"]][0] <= r["rule_number"] <= MDR_GROUPS[r["group"]][1],
        "title is not the title of rule {rule_number}":
            lambda d, r: r["title"].startswith(f"Rule {r['rule_number']}: "),
        "mdcg_reference does not cite rule {rule_number}":
            lambda d, r: r["mdcg_reference"].endswith(f"(Rule {r['rule_number']})"),
        "seal_url is not the page of rule {rule_number}":
            lambda d, r: r["seal_url"].startswith(f"{SEAL}/eu-mdr-classification/rule-{r['rule_number']}-"),
    },
)
FILES[ANNEXES] = Table(
    key="id", size=18,
    columns={
        "id": SLUG,
        "domain": one_of("Annex 11", "Draft Annex 22 (AI)"),
        **each(TEXT, "eu_clause title"),
        "criticality": one_of("Critical", "Major"),
        **each(TEXT, "part_11_mapping fda_csa_mapping requirement auditor_check"),
    },
    rules={
        "domain does not go with {id}": lambda d, r: re.sub(r"\D", "", r["domain"]) == re.findall(r"\d+", r["id"])[0],
        "eu_clause is not in {domain}": lambda d, r: re.search(r"Annex \d+", r["domain"])[0] in r["eu_clause"],
    },
)
FILES[CLAUSES] = Table(
    key="slug", size=116,
    columns=same({
        "slug": SLUG,
        "framework": one_of(
            "21 CFR Part 11", "21 CFR Part 211", "EU GMP Annex 1", "EU GMP Annex 11", "ISO 13485 / QMSR"
        ),
        **each(TEXT, "code title"),
        "theme": one_of(
            "access-signatures", "audit-data-integrity", "qms-risk-capa", "records-archiving",
            "suppliers-manufacturing", "validation",
        ),
        "requirement": TEXT,
        **each(Whole(optional=True), "fy23To25Drug483Citations fy2026QmsrCitations"),
        "crossReference": TEXT,
        **each(LINK, "primarySourceUrl sealUrl markdownUrl"),
    }),
    equal={
        "fy23To25Drug483Citations": lambda d, r: (  # a section includes its paragraphs
            sum(y["total"] for y in d[CITED] if f"{y['reference']}(".startswith(f"{r['code']}("))
            if r["framework"] == "21 CFR Part 211" else None
        ),
        "fy2026QmsrCitations": lambda d, r: (
            find(d[CROSSWALK], iso_13485_clause=r["code"])["fy2026_qmsr_citations"]
            if r["framework"] == "ISO 13485 / QMSR" else None
        ),
        "sealUrl": lambda d, r: f"{SEAL}/regulatory-clauses/{r['slug']}",
        "markdownUrl": lambda d, r: f"{SEAL}/regulatory-clauses/{r['slug']}.md",
    },
    rules={
        "slug does not go with the framework {framework}": lambda d, r: r["slug"].startswith(
            "qmsr-" if "QMSR" in r["framework"] else slug(r["framework"].replace("Part ", "")) + "-"
        ),
        "slug does not go with the section {code}":
            lambda d, r: "CFR" not in r["framework"] or r["slug"].startswith(slug(r["code"])),
        "primarySourceUrl is not the page of {code}": lambda d, r: (
            "CFR" not in r["framework"]
            or last(r["primarySourceUrl"]) == f"section-{re.search(r'[0-9]+[.][0-9]+', r['code'])[0]}"
        ),
    },
)
FILES["gxp-regulatory-clauses.json"] = Document(
    {"updated": DATE, "total": COUNT, "clauses": RowsOf(CLAUSES)}, equal={"total": lambda d: len(d[CLAUSES])}
)
FILES[GLOSSARY] = Table(
    key="id", at_least=125,
    columns=same({
        "id": SLUG, **each(TEXT, "acronym term category definition regulatoryBasis"), **each(LINK, "sealUrl guideUrl"),
    }),
    equal={"sealUrl": lambda d, r: f"{SEAL}/gxp-glossary#{r['id']}"},
    rules={
        "guideUrl is not the page of a published clause": lambda d, r: (
            "/regulatory-clauses/" not in r["guideUrl"] or r["guideUrl"] in (y["sealUrl"] for y in d[CLAUSES])
        ),
    },
)
FILES["gxp-regulatory-glossary.json"] = Document(
    {"updated": DATE, "total": COUNT, "terms": RowsOf(GLOSSARY)}, equal={"total": lambda d: len(d[GLOSSARY])}
)

# The enforcement report, which repeats figures from the files above. Its 503B figures come from an older snapshot.

REPORT = "2026-fda-gxp-enforcement-summary.json"


def path(url: str) -> str:
    return url.removeprefix("https://seal.run")


FILES[REPORT] = Document(
    {
        **each(LINK, "reportUrl markdownUrl mcpEndpoint"), "snapshotDate": DATE, "wlWindow": TEXT,
        **each(COUNT, "drug483Fy23 drug483Fy25 biologics483Fy23 biologics483Fy25 device483Fy23 device483Fy25"),
        **each(Whole(low=-100), "drug483PctChange biologics483PctChange"),
        **each(COUNT, "totalWarningLetters wlClosed totalRecalls totalClassI"),
        **each(COUNT, "total503b states503b f503bWith483 f503bSterileBulk"),
        "topDrug483": [{**each(TEXT, "reference short href"), **each(COUNT, "fy2025 total"), "rate2025": RATE}],
        "topQmsr": Items({**each(TEXT, "reference short href"), "total": COUNT}, 10, "total"),
        "wlByArea": [{"area": WARNING_AREA, "count": COUNT}],
        "topWlTopics": Items({**each(TEXT, "name href"), **each(COUNT, "total closed")}, 8),
        "topRecallCauses": [{**each(TEXT, "name href"), "area": AREA, **each(COUNT, "classI total")}],
        "top503bStates": Items({**each(TEXT, "stateName href"), **each(COUNT, "count with483")}, 8, "count"),
    },
    equal={
        "drug483Fy23": lambda d: inspections(d, "Drugs")["fy2023"],
        "drug483Fy25": lambda d: inspections(d, "Drugs")["fy2025"],
        "drug483PctChange": lambda d: percent(d[REPORT]["drug483Fy25"], d[REPORT]["drug483Fy23"]) - 100,
        "biologics483Fy23": lambda d: inspections(d, "Biologics")["fy2023"],
        "biologics483Fy25": lambda d: inspections(d, "Biologics")["fy2025"],
        "biologics483PctChange":
            lambda d: percent(d[REPORT]["biologics483Fy25"], d[REPORT]["biologics483Fy23"]) - 100,
        "device483Fy23": lambda d: inspections(d, "Devices")["fy2023"],
        "device483Fy25": lambda d: inspections(d, "Devices")["fy2025"],
        "topDrug483": lambda d: [
            copy(
                r, reference="reference", short="short_description", fy2025="fy2025_or_latest", total="total",
                rate2025="rate_per_100_fy2025",
            ) | {"href": path(r["seal_explorer_url"])}
            for r in sorted(select(d[CITED], area="Drugs"), key=lambda r: -r["fy2025_or_latest"])[:10]
        ],
        "topQmsr[].total": lambda d, x: next(  # a crosswalk row can also name several clauses
            (r["fy2026_qmsr_citations"] for r in d[CROSSWALK] if r["iso_13485_clause"] == x["reference"]), x["total"]
        ),
        "wlWindow": lambda d: " to ".join(years(d[WARNINGS], "issued")),
        "totalWarningLetters": lambda d: len(d[WARNINGS]),
        "wlClosed": lambda d: count(d[WARNINGS], has_closeout=True),
        "wlByArea": lambda d: [
            {"area": area, "count": letters} for area, letters in tally(r["area"] for r in d[WARNINGS]).items()
        ],
        "topWlTopics[].total": lambda d, x: count(d[WARNINGS], topics=last(x["href"])),
        "topWlTopics[].closed": lambda d, x: count(d[WARNINGS], topics=last(x["href"]), has_closeout=True),
        "totalRecalls": lambda d: recall_records(d, "total"),
        "totalClassI": lambda d: recall_records(d, "classI"),
        "topRecallCauses": lambda d: [
            copy(r, name="root_cause", area="area", classI="class_i", total="total_recalls")
            | {"href": path(r["seal_explorer_url"])}
            for r in sorted(d[CAUSES], key=lambda r: -r["class_i"])[:8]
        ],
    },
)

# Figures in README.md: the text around them, with {} for each number, and what the numbers must be.

CLAIMS = {
    r"Non-Compliance Reports \((\d+)–(\d+)\)": lambda d: years(d[NCRS], "issueDate"),
    r"`all {} NCRs csv`": lambda d: len(d[NCRS]),
    r"{} NCRs \({} EMA \+ {} UK MHRA; {}% Prohibition of Supply\)": lambda d: (
        len(d[NCRS]), count(d[NCRS], source=EMA), count(d[NCRS], source=MHRA),
        percent(count(d[NCRS], actionTaken="Prohibition of Supply"), len(d[NCRS])),
    ),
    r"{} MHRA register records, {} MHRA inspection citations \(2018–2019\)":
        lambda d: (d[EU]["mhraRegister"]["totalRecords"], total(d[EU]["deficiencies"], "mhraTotalCitations")),
    r"\(CRLs, (\d+)–(\d+)\)": lambda d: years(d[LETTERS], "letter_date"),
    r"`all {} csv`": lambda d: len(d[LETTERS]),
    r"{} letters, (\w+ \d+) to (\w+ \d+) \(\*\*{}%\*\* cite facility GMP, CMC or sterility\)": lambda d: (
        len(d[LETTERS]), f"{d[LETTERS][-1]['letter_date']:%B %Y}", f"{d[LETTERS][0]['letter_date']:%B %Y}",
        percent(count(d[LETTERS], deficiencies=QUALITY), len(d[LETTERS])),
    ),
    r"\({} letters, (\d+)–(\d+)\):\*\* \*\*`{}%` \(`{}/{}`\)\*\* cite facility GMP": lambda d: (
        len(d[LETTERS]), *years(d[LETTERS], "letter_date"),
        percent(d[CRL]["anyFacilityOrCmcCount"], len(d[LETTERS])), d[CRL]["anyFacilityOrCmcCount"], len(d[LETTERS]),
    ),
    r"\*\*`{}%` \(`{}/{}`\)\*\* do so without any clinical": lambda d: (
        percent(d[CRL]["facilityOrCmcOnlyCount"], len(d[LETTERS])), d[CRL]["facilityOrCmcOnlyCount"], len(d[LETTERS]),
    ),
    r"`{}` biologics \(BLA\) letters, `{}%` cite product quality, `{}%` facility inspections and `{}%` clinical":
        lambda d: (d[CRL]["blaCount"], *(
            percent(d[CRL][f"bla{reason}Count"], d[CRL]["blaCount"]) for reason in ("Cmc", "Facility", "Clinical")
        )),
    r"FDA labels `{}` of the letters complete responses": lambda d: count(d[LETTERS], letter_type="COMPLETE RESPONSE"),
    r"\((?:DMFs, )?(Q\d \d+)\)": lambda d: d[DMF]["quarter"],
    r"`?{}`? active DMFs": lambda d: d[DMF]["activeCount"],
    r"`?{}`? Type II APIs, `?{}`? Type III(?: packaging)?, `?{}`? Type IV(?: excipients)?, `?{}`? Type V":
        lambda d: tuple(d[DMF]["byTypeActive"][kind] for kind in ("II", "III", "IV", "V")),
    r"{}`? device listings[^(]*\(`?{}k\+`? by contract manufacturers, `?{}k\+`? by contract sterilizers": lambda d: (
        d[SITES]["totalListings"], *(
            find(d[SITES]["establishmentTypes"], slug=f"contract-{kind}")["count"] // 1000
            for kind in ("manufacturers", "sterilizers")
        ),
    ),
    r"Adverse Events \((\d+)–(\d+)\)": lambda d: tuple(d[MAUDE]["window"].split(" to ")),
    r"{}M\+`? (?:reports to date|MAUDE adverse event reports\*\*) \(`?{}M\+`? received in 2025–2026": lambda d: (
        d[MAUDE]["totalHistoricalRecords"] // 10**5 / 10, d[MAUDE]["total2025To2026"] // 10**5 / 10,
    ),
    r"{} products \({} active, {} discontinued\), {} active patent listings, {} active exclusivity listings":
        lambda d: (
            d[ORANGE]["totalProducts"], d[ORANGE]["activeRxProducts"] + d[ORANGE]["activeOtcProducts"],
            d[ORANGE]["discontinuedProducts"], d[ORANGE]["activePatentListings"],
            d[ORANGE]["activeExclusivityListings"],
        ),
    r"`(EOBZIP_[\w.]+)`": lambda d: d[ORANGE]["editionFilename"],
    r"{} licensed BLAs \({} 351\(a\), {} 351\(k\) biosimilars, {} interchangeables, {} reference clusters\)":
        lambda d: tuple(d[PURPLE][key] for key in (
            "totalLicensedBlas", "biologics351aCount", "biosimilars351kCount", "interchangeableCount",
            "biosimilarGroupsCount",
        )),
    r"Monthly Release \(`(\w+ \d+)`\)": lambda d: d[PURPLE]["releaseLabel"],
    r"Supplement Tracks \((\d+)-(\d+)\)": lambda d: tuple(d[PMA]["window"].split(" to ")),
    r"{} PMA originals and supplements to date; {} decisions in 2024-2026, {} of them originals \(`{}d` median\)":
        lambda d: tuple(d[PMA][key] for key in (
            "totalHistoricalRecords", "total2024To2026", "originalPmas2024To2026", "originalMedianReviewDays",
        )),
    r"{} tracks & {} panels": lambda d: (len(d[PMA_TRACKS]), len(d[PMA_PANELS])),
    r"{} product codes, {} of them in the {} panels summarized":
        lambda d: (d[CLASSES]["totalProductCodes"], total(d[CLASS_PANELS], "total_codes"), len(d[CLASS_PANELS])),
    r"{} active guidances": lambda d: len(d[GUIDANCE]),
    r"`{}` official life-sciences guidances\*\* \(`{}` Final, `{}` Draft, `{}` open for .* comments on (\d+ \w+ \d+)\)":
        lambda d: (
            len(d[GUIDANCE]), count(d[GUIDANCE], status="Final"), count(d[GUIDANCE], status="Draft"),
            count(d[GUIDANCE], open_for_comment=True), in_words(d[GUIDANCE_JSON]["lastUpdated"]),
        ),
    r"Review Times \((\d+)–(\d+)\)": lambda d: tuple(d[CLEARED]["window"].split(" to ")),
    r"{} clearances, summarized for {} panels & the top {} product codes":
        lambda d: (d[CLEARED]["total2024To2026"], len(d[K_PANELS]), len(d[K_CODES])),
    r"`{}` clearances with an overall median of \*\*`{}` days\*\* "
    r"\(`{}d` ([\w ,/]+) to `{}d` ([\w ,/]+), across `{}` panels\)": lambda d: (
        d[CLEARED]["total2024To2026"], d[CLEARED]["overallMedianReviewDays"], *(
            panel[column] for end in (min, max) for panel in [end(d[K_PANELS], key=lambda r: r["median_review_days"])]
            for column in ("median_review_days", "panel_name")
        ), len(d[K_PANELS]),
    ),
    r"#1 cleared product code is \*\*`(\w+)`\*\* \(([^—]+) — `{}` clearances, `([^`]+)`, median `{}d`\)":
        lambda d: tuple(d[K_CODES][0][column] for column in (
            "product_code", "device_name", "clearances_2024_2026", "regulation_number", "median_review_days",
        )),
    r"{} package listings across {} drugs \({} currently in shortage, {} of them injectable\)": lambda d: (
        total(d[SHORTAGES], "total_ndcs"), len(d[SHORTAGES]), count(d[SHORTAGES], status="Current"),
        count(d[SHORTAGES], status="Current", is_sterile_injectable=True),
    ),
    r"`{}` drugs in shortage\*\* \(`{}` package listings\), of which \*\*`{}` \(`{}%`\) are injectable": lambda d: (
        count(d[SHORTAGES], status="Current"), total(d[SHORTAGES], "active_ndcs"),
        count(d[SHORTAGES], status="Current", is_sterile_injectable=True), percent(
            count(d[SHORTAGES], status="Current", is_sterile_injectable=True), count(d[SHORTAGES], status="Current"),
            places=1,
        ),
    ),
    r"{} cited sections of 21 CFR \({} drug, {} device\)":
        lambda d: (len(d[CITED]), count(d[CITED], area="Drugs"), count(d[CITED], area="Devices")),
    r"Drug Form 483s:\*\* \+{}% from FY2023 \({}\) to FY2025 \({}\)":
        lambda d: tuple(d[REPORT][f"drug483{key}"] for key in ("PctChange", "Fy23", "Fy25")),
    r"Biologics Form 483s:\*\* \+{}% \({} to {}\)":
        lambda d: tuple(d[REPORT][f"biologics483{key}"] for key in ("PctChange", "Fy23", "Fy25")),
    r"ISO 13485 Clause ([\d.]+) \(Risk management\) ranked #1 with `{}` citations":
        lambda d: (d[REPORT]["topQmsr"][0]["reference"].split()[-1], d[REPORT]["topQmsr"][0]["total"]),
    r"Warning Letters \((\d+)–(\d+)\)": lambda d: years(d[WARNINGS], "issued"),
    r"{} letters \(CDER": lambda d: len(d[WARNINGS]),
    # Either wording: a plain count, or a dated one that says how many facilities give a location.
    r"{} (?:active sites|facilities on (\d+ \w+ \d+)\. Of these, {} list a location) across {} US states":
        lambda d: (
            len(d[FACILITIES]),
            in_words(d[FACILITIES_JSON]["downloaded"]),
            sum(r["state_code"] is not None for r in d[FACILITIES]), d[FACILITIES_JSON]["statesCount"],
        ),
    r"Device Recalls \((\d+)–(\d+)\)":
        lambda d: tuple(end(year for area in d[CAUSES_JSON]["totals"].values() for year in area) for end in (min, max)),
    r"{} classified recall records \([^)]*\) across {} root causes":
        lambda d: (d[CAUSES_JSON]["totalUniqueRecalls"], len(d[CAUSES])),
    r"{} legacy QSR sections": lambda d: len(d[CROSSWALK]),
    r"All {} Annex VIII rules": lambda d: len(d[MDR]),
    r"{} operational controls": lambda d: len(d[ANNEXES]),
    r"{} regulatory clauses & {} GxP definitions": lambda d: (len(d[CLAUSES]), len(d[GLOSSARY])),
    r"`{}` cells break a rule but stay as they are": lambda d: len(KNOWN),
}
NAMES = "|".join((  # digits in the README tables that are part of a name
    r"\]\([^)]*\)", r"`python3 [^`]*`", r"Python 3\.10", r"\(\w+ \d+ Snapshot\)", r"2017/745", r"MDCG 2021-24",
    r"FY\d+", r"21 CFR(?: [\d./-]+)?", r"Part \d+", r"Annex \d+(?:/\d+| & \d+)?", r"503[Bb]", r"510\(k\)",
    r"351\([ak]\)", r"Form 483", r"Rule 11", r"ISO 13485(?::2016)?", r"89 FR 7496", r"Vol\. 4", r"4-Way", r"#1",
))

# Cells that break a rule but stay as they are, each for the reason given. The check fails if one of them changes.

GUIDANCE_PAGE = "https://www.fda.gov/regulatory-information/search-fda-guidance-documents/"
WARNING_PAGE = "https://www.fda.gov/inspections-compliance-enforcement-and-criminal-investigations/warning-letters/"
FIRM_PAGE = f"{SEAL}/fda-recall-explorer/firm/"


def known(file: str, column: str, start: str, values: dict[str, str]) -> dict[tuple[str, str, str], str]:
    return {(file, start + key, column): value for key, value in values.items()}


KNOWN = {
    # FDA's pages give these, although they are not one docket number. (The first cell omits a note on its second one.)
    **known(GUIDANCE, "docket", GUIDANCE_PAGE, {
        "ich-q3c-maintenance-procedures-guidance-industry-q3c-impurities-residual-solvents":
            "FDA-2010-N-0327 (Cumene) FDA-2015-D-3474",
        "q3br-impurities-new-drug-products-revision-3": "FDA-1996-D-0048 (Revision 1)",
        "180-day-generic-drug-exclusivity-under-hatch-waxman-amendments-federal-food-drug-and-cosmetic-act":
            "FDA-1998-D-101c",
        "standards-prompt-review-efficacy-supplements-including-priority-efficacy-supplements": "98-0276",
        "guidance-human-somatic-cell-therapy-and-gene-therapy": "FDA-2009-D-0132-0016",
        "good-laboratory-practice-regulations-management-briefings-post-conference-report-aug-1979":
            "FDA-1976-N-0476-0380",
    }),
    # FDA's own quotation marks.
    **known(GUIDANCE, "title", GUIDANCE_PAGE, {
        "toll-free-number-labeling-and-related-requirements-over-counter-and-prescription-drugs-marketed":
            '"Toll-Free Number Labeling and Related Requirements for Over-the-Counter and Prescription Drugs '
            'Marketed With Approved Applications"',
    }),
    # The letter is dated 22 October 2024. FDA's index and link say 22 November, after FDA had posted it.
    **known(WARNINGS, "issued", WARNING_PAGE, {
        "argon-medical-productions-vertrieb-gesellschaft-mbh-co-694763-11222024": "2024-10-22",
    }),
    # FDA gives this letter 15 December 2021, the day after it was posted.
    **known(WARNINGS, "posted", WARNING_PAGE, {"cooper-institute-619233-12152021": "2021-12-14"}),
    # The issuing office on FDA's page.
    **known(WARNINGS, "office", WARNING_PAGE, {"wipro-unza-singapore-private-limited-660735-12212023": "Drug"}),
    # openFDA gives this letter no application number, and a note instead of a file name.
    **known(LETTERS, "application_number", "", {"unknown-2026-02-27": "Unknown"}),
    **known(LETTERS, "pdf_file", "", {"unknown-2026-02-27": "Under Review for Release"}),
    # FDA had not yet classified one recall of each firm.
    **known(FIRMS, "total_recalls", FIRM_PAGE, {
        "jiangsu-shenli-medical-production-co-ltd-device": "88", "icu-medical-inc-device": "85",
    }),
    # seal.run has no page for these yet, so their links go to the list.
    **known(BIOSIMILARS, "seal_url", "", {"simponi-aria-golimumab": f"{SEAL}/fda-purple-book"}),
    **known(WARNINGS, "seal_brief_url", WARNING_PAGE, {
        "robbins-instruments-llc-687984-01212025": f"{SEAL}/fda-warning-letters",
    }),
}

# fmt: on

SCHEMA = Schema(
    files=FILES,
    claims=CLAIMS,
    claims_between=("## Included Datasets", "## Quick Usage"),
    not_claims=NAMES,
    known=KNOWN,
)


def main() -> int:
    data = ROOT / "data"
    files = {str(file.relative_to(data)): file.read_bytes() for file in data.rglob("*") if file.is_file()}
    problems = validate(SCHEMA, files, (ROOT / "README.md").read_text(encoding="utf-8"))
    for problem in problems:
        print(problem if problem.file == "README.md" else f"data/{problem}")
    if problems:
        print(f"\n{len(problems)} problems in {len({problem.file for problem in problems})} files.")
        return 1
    print(f"{len(files)} files and the figures in README.md match the schema.")
    print(f"{len(KNOWN)} cells break a rule but stay as they are; KNOWN in this script gives the reasons.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
