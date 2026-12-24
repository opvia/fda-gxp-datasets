#!/usr/bin/env python3
"""Write datapackage.json: where each file in data/ comes from, and its SHA-256 checksum.

    python3 scripts/provenance.py

Run it after any change to data/, and commit the result with the change. Dates come from the data files
where they have one. Everything else is in DATASETS below, so edit that text and not datapackage.json.

Needs Python 3.9 or later. It uses no third-party packages and no network connection.
"""

from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DESCRIPTOR = "datapackage.json"

# What a file is.
RECORDS = "official records"
SUMMARY = "derived summary"
REFERENCE = "publisher's reference"

DESCRIPTION = (
    "Where each file in data/ comes from. `kind` is 'official records' (rows taken from the source, "
    "sometimes with columns added by the publisher, Seal), 'derived summary' (counts and groups that Seal "
    "worked out from official records) or 'publisher's reference' (summaries, mappings and definitions that "
    "Seal wrote, which are not legal text). `asOf` is the date the data describes: the source's own date for "
    "it where there is one, otherwise the date it was downloaded or checked. `terms` are the source's "
    "conditions for reuse. The CC0 licence covers only Seal's own work in these files, not the source "
    "material. The authorities named here have not reviewed or endorsed this repository."
)

FDA = "U.S. Food and Drug Administration (FDA)"
COMMISSION = "European Commission"
SEAL = "Seal (Opvia Ltd.)"

# The sources' conditions for reuse.
FDA_TERMS = {
    "title": "FDA website policies",
    "path": "https://www.fda.gov/about-fda/about-website/website-policies",
    "description": "In the public domain unless noted. Crediting FDA is appreciated but not required.",
}
OPENFDA_TERMS = {
    "title": "openFDA licence",
    "path": "https://open.fda.gov/license/",
    "description": "In the public domain under CC0 1.0 unless noted. Do not imply that FDA endorses your work.",
}
US_LAW_TERMS = {
    "title": "17 U.S.C. 105",
    "path": "https://www.copyright.gov/title17/92chap1.html#105",
    "description": "Copyright does not protect works of the U.S. government.",
}
COMMISSION_TERMS = {
    "title": "European Commission legal notice",
    "path": "https://commission.europa.eu/legal-notice_en",
    "description": "CC BY 4.0 unless noted: give credit and say what you changed.",
}

# Warnings that apply to more than one dataset.
YEAR_TO_DATE = "The 2026 figures stop at the date in `asOf`."
FORM_483_GAPS = "FDA warns that its spreadsheets leave out Form 483s that were prepared by hand."
RECALL_WARNING = (
    "FDA warns against using this data to issue alerts to the public or to track the lifecycle of a recall."
)
RECALL_RECORDS = "FDA numbers each recalled product separately, so one recall can count several times."


def source(title: str, path: str, version: str = "") -> dict:
    return {"title": title, "path": path, **({"version": version} if version else {})}


OPENFDA = "https://open.fda.gov/apis"
WARNING_LETTER_PAGE = (
    "https://www.fda.gov/inspections-compliance-enforcement-and-criminal-investigations"
    "/compliance-actions-and-activities/warning-letters"
)
OUTSOURCING_PAGE = "https://www.fda.gov/drugs/human-drug-compounding/registered-outsourcing-facilities"
DEVICE_CLASSES = source("openFDA device classification", f"{OPENFDA}/device/classification/")
DRUG_RECALLS = source("openFDA drug enforcement reports", f"{OPENFDA}/drug/enforcement/")
DEVICE_RECALLS = source("openFDA device enforcement reports", f"{OPENFDA}/device/enforcement/")
QMSR_RULE = source(
    "Quality Management System Regulation final rule",
    "https://www.federalregister.gov/documents/2024/02/02/2024-01709"
    "/medical-devices-quality-system-regulation-amendments",
    "89 FR 7496, in force since 2 February 2026",
)
# FDA's spreadsheet for each fiscal year, and its date.
FORM_483 = {
    year: source(
        f"FDA inspection observations, fiscal year {year}",
        f"https://www.fda.gov/media/{number}/download?attachment",
        date,
    )
    for year, number, date in (
        (2023, 174101, "22 November 2023"),
        (2024, 185090, "13 January 2025"),
        (2025, 190190, "16 December 2025"),
        (2026, 197403, "17 December 2026"),
    )
}
ANNEX_11 = source(
    "EU GMP Annex 11, Computerised Systems",
    "https://health.ec.europa.eu/system/files/2016-11/annex11_01-2011_en_0.pdf",
    "January 2011",
)
PART_11 = source("21 CFR Part 11", "https://www.ecfr.gov/current/title-21/chapter-I/subchapter-A/part-11")

# One entry per dataset. `files` gives each file's kind and what it holds. `as_of` is only for a dataset
# whose JSON files give no date.
DATASETS = [
    {
        "title": "EU and UK GMP non-compliance reports",
        "authority": [
            "National competent authorities of the EEA, through the European Medicines Agency (EMA)",
            "Medicines and Healthcare products Regulatory Agency (MHRA)",
        ],
        "sources": [
            source("EudraGMDP", "https://eudragmdp.ema.europa.eu/inspections/gmpc/searchGMPNonCompliance.do"),
            source("MHRA GMDP register", "https://cms.mhra.gov.uk/mhra/gmp"),
            source(
                "MHRA good manufacturing practice inspection deficiencies",
                "https://www.gov.uk/government/statistics/good-manufacturing-practice-inspection-deficiencies",
                "2018 and 2019",
            ),
        ],
        "terms": [
            {
                "title": "EMA legal notice",
                "path": "https://www.ema.europa.eu/en/about-us/about-website/legal-notice",
                "description": "EMA's own material may be reused if EMA is acknowledged as the source. "
                "This does not extend to material supplied by others.",
            },
            {
                "title": "MHRA GMDP conditions of use",
                "path": "https://cms.mhra.gov.uk/terms-and-conditions",
                "description": "These conditions apply to the MHRA register.",
            },
            {
                "title": "Open Government Licence v3.0",
                "path": "https://www.nationalarchives.gov.uk/doc/open-government-licence/version/3/",
                "description": "Applies to MHRA's inspection deficiency figures. Credit the source.",
            },
        ],
        "method": "Taken from the reports in EudraGMDP and the MHRA register. The publisher sorted the actions "
        "and deficiencies into categories. The inspection deficiency totals are MHRA's published figures.",
        "limitations": [
            "EMA warns that national authorities supply the EudraGMDP reports, and that it accepts no "
            "responsibility for them. Authorities can leave some details out of public view.",
            "Both registers change. On 24 December 2026, EudraGMDP listed one report more than these files.",
            "The deficiency categories are approximate. A broader search of the same text adds categories to "
            "38 of the 89 reports.",
        ],
        "files": {
            "eu-uk-gmp-ncrs.csv": (RECORDS, "One row per report"),
            "eu-uk-gmp-summary.json": (SUMMARY, "Totals by year, action, deficiency and MHRA register country"),
        },
    },
    {
        "title": "FDA complete response letters",
        "authority": [FDA],
        "sources": [source("openFDA complete response letters", f"{OPENFDA}/transparency/completeresponseletters/")],
        "terms": [OPENFDA_TERMS],
        "method": "Taken from openFDA. The deficiency categories are the publisher's own, from keyword searches "
        "of each letter's text.",
        "limitations": [
            "This is not every letter that FDA has sent. FDA is still adding letters, and removes confidential "
            "details from them.",
            "The letters date from 2002, although the file name says 2020. 158 of the 467 are from before 2020.",
            "A few of the 467 are other kinds of letter, such as tentative approvals.",
            "Keyword searches can miss a deficiency or add a wrong one. 31 letters have no category.",
        ],
        "files": {
            "fda-complete-response-letters-2020-2026.csv": (RECORDS, "One row per letter"),
            "fda-crl-deficiencies-summary.csv": (SUMMARY, "One row per deficiency category"),
            "fda-crl-top-sponsors.csv": (SUMMARY, "The 40 companies with the most letters"),
            "fda-crl-summary.json": (SUMMARY, "Totals by year, category and company, with sample letters"),
        },
    },
    {
        "title": "FDA drug master files",
        "authority": [FDA],
        "sources": [
            source(
                "List of Drug Master Files",
                "https://www.fda.gov/drugs/drug-master-files-dmfs/list-drug-master-files-dmfs",
            )
        ],
        "terms": [FDA_TERMS],
        "method": "Counted from FDA's quarterly list. The publisher grouped different names for the same subject.",
        "limitations": [
            "FDA does not approve or disapprove drug master files (21 CFR 314.420). \"Active\" is only a file's "
            "status on FDA's list.",
            "A subject's count can be higher than a search of FDA's list for its exact name. In the list for the "
            "third quarter of 2026, semaglutide has 74 here and 60 under that exact name.",
        ],
        "files": {
            "fda-dmf-top-holders.csv": (SUMMARY, "The 40 holders with the most active files"),
            "fda-dmf-top-subjects.csv": (SUMMARY, "The 50 subjects with the most active files"),
            "fda-dmf-summary.json": (SUMMARY, "Totals by type, status and year, with top holders and subjects"),
        },
    },
    {
        "title": "FDA device establishment registrations and listings",
        "authority": [FDA],
        "sources": [source("openFDA registrations and listings", f"{OPENFDA}/device/registrationlisting/")],
        "terms": [OPENFDA_TERMS],
        "method": "Counted from openFDA's registration and listing records.",
        "limitations": [
            "The totals count listings, not facilities. A facility has one listing for each device it lists.",
            "Registration does not mean that FDA has approved an establishment or its products (21 CFR 807.39).",
            "One listing can have several establishment types, so the types add up to more than the total.",
        ],
        "files": {
            "fda-establishments-countries.csv": (SUMMARY, "The 15 countries with the most listings"),
            "fda-establishments-types.csv": (SUMMARY, "One row per establishment type"),
            "fda-establishments-summary.json": (SUMMARY, "Totals by type, country, US state and product code"),
        },
    },
    {
        "title": "FDA medical device adverse event reports (MAUDE), 2025 to 2026",
        "authority": [FDA],
        "sources": [source("openFDA device adverse events", f"{OPENFDA}/device/event/")],
        "terms": [OPENFDA_TERMS],
        "method": "Counted from the reports in openFDA that FDA received in 2025 or 2026.",
        "limitations": [
            "FDA warns that these reports can be incomplete, inaccurate, untimely, unverified or biased. They "
            "cannot show how often an event happens, or that a device caused it.",
            "A report can name several problems, so the problem counts overlap.",
            YEAR_TO_DATE,
        ],
        "files": {
            "fda-maude-top-problems.csv": (SUMMARY, "The 20 most reported device problems"),
            "fda-maude-top-manufacturers.csv": (SUMMARY, "The 30 manufacturers with the most reports"),
            "fda-maude-summary.json": (SUMMARY, "Totals by year, problem and manufacturer, with sample reports"),
        },
    },
    {
        "title": "FDA Orange Book patents and exclusivities",
        "authority": [FDA],
        "sources": [
            source(
                "Orange Book data files",
                "https://www.fda.gov/drugs/drug-approvals-and-databases/orange-book-data-files",
            )
        ],
        "terms": [FDA_TERMS],
        "method": "Counted from one monthly edition of FDA's data files, which `editionFilename` in the JSON "
        "file names. The publisher chose the 120 featured drugs.",
        "limitations": [
            "FDA publishes patent numbers and expiry dates as the applicant submitted them.",
            "Patents are counted as listings. One patent has a listing for each product it covers.",
            "Figures for 2026 cover the whole year, including listings that had expired by the date in `asOf`.",
            "`active_andas` counts generics with the same active ingredient in any form, so some are not "
            "substitutes for the featured drug.",
        ],
        "files": {
            "fda-orange-book-patent-cliff-2026-2032.csv": (SUMMARY, "Expiring listings, one row per year"),
            "fda-orange-book-featured-rlds.csv": (SUMMARY, "120 featured reference drugs"),
            "fda-orange-book-summary.json": (SUMMARY, "Totals, exclusivity types and featured drugs"),
        },
    },
    {
        "title": "FDA Purple Book biologics and biosimilars",
        "authority": [FDA],
        "sources": [source("Purple Book monthly data", "https://purplebooksearch.fda.gov/downloads")],
        "terms": [FDA_TERMS],
        "method": "Counted from FDA's monthly file. The publisher chose the 150 featured biologics.",
        "limitations": [
            "FDA warns that a missing exclusivity date does not mean a product was not eligible, because it has "
            "not decided the date of first licensure for every product.",
        ],
        "files": {
            "fda-purple-book-biosimilar-groups.csv": (SUMMARY, "One row per reference product with biosimilars"),
            "fda-purple-book-featured-biologics.csv": (RECORDS, "150 featured biologics"),
            "fda-purple-book-summary.json": (SUMMARY, "Totals, exclusivity expiry years and applicants"),
        },
    },
    {
        "title": "FDA premarket approvals (PMA), 2024 to 2026",
        "authority": [FDA],
        "sources": [source("openFDA premarket approval", f"{OPENFDA}/device/pma/")],
        "terms": [OPENFDA_TERMS],
        "method": "Counted from openFDA's records with a decision in 2024, 2025 or 2026. Review time is the "
        "number of calendar days from the date FDA received the submission to its decision.",
        "limitations": [
            "Only about 2% of these decisions are on original applications. The rest are on supplements, which "
            "change a device that already has approval.",
            YEAR_TO_DATE,
        ],
        "files": {
            "fda-pma-supplement-tracks-2024-2026.csv": (SUMMARY, "One row per type of submission"),
            "fda-pma-specialty-panels-2024-2026.csv": (SUMMARY, "One row per review panel"),
            "fda-pma-summary.json": (SUMMARY, "Totals, types of submission and top applicants"),
        },
    },
    {
        "title": "FDA medical device classification",
        "authority": [FDA],
        "sources": [DEVICE_CLASSES],
        "terms": [OPENFDA_TERMS],
        "method": "Counted from openFDA's classification records, one for each FDA product code. The publisher "
        "chose the 80 featured codes.",
        "limitations": [
            "The 80 featured codes are not a representative sample of all the codes.",
            "An exemption from 510(k) has limits, set out in section 9 of each classification part, such as "
            "21 CFR 862.9.",
        ],
        "files": {
            "fda-device-classification-panels.csv": (SUMMARY, "One row per review panel"),
            "fda-device-classification-featured-codes.csv": (RECORDS, "80 featured product codes"),
            "fda-device-classification-summary.json": (SUMMARY, "Totals by class, panel and submission type"),
        },
    },
    {
        "title": "FDA guidance documents",
        "authority": [FDA],
        "sources": [
            source(
                "Search for FDA Guidance Documents",
                "https://www.fda.gov/regulatory-information/search-fda-guidance-documents",
            )
        ],
        "terms": [FDA_TERMS],
        "method": "Taken from FDA's list, for six centers and offices: CBER, CDER, CDRH, OCE, OCP and OII. The "
        "publisher assigned the topics.",
        "limitations": [
            "FDA's site refuses automated downloads of the full list, so the number of documents has not been "
            "rechecked since the date in `asOf`.",
            "Comment periods end, so check `comment_close` before relying on `open_for_comment`.",
        ],
        "files": {
            "fda-guidance-documents.csv": (RECORDS, "One row per document"),
            "fda-guidance-documents.json": (RECORDS, "The same documents, with totals"),
        },
    },
    {
        "title": "FDA 510(k) clearances, 2024 to 2026",
        "authority": [FDA],
        "sources": [source("openFDA 510(k)", f"{OPENFDA}/device/510k/"), DEVICE_CLASSES],
        "terms": [OPENFDA_TERMS],
        "method": "Counted from openFDA's records with a decision in 2024, 2025 or 2026. Review time is the "
        "number of calendar days from the date FDA received the submission to its decision.",
        "limitations": [
            "A 510(k) clearance is not FDA approval of the device (21 CFR 807.97).",
            "Review times include days when a submission was on hold.",
            "`sampled_count` is the number of clearances behind a panel's review times.",
            YEAR_TO_DATE,
        ],
        "files": {
            "fda-510k-specialty-panels-2024-2026.csv": (SUMMARY, "One row per review panel"),
            "fda-510k-top-50-product-codes-2024-2026.csv": (SUMMARY, "The 50 most cleared product codes"),
            "fda-510k-benchmarks-2024-2026.json": (SUMMARY, "Totals by year, panel, product code and applicant"),
        },
    },
    {
        "title": "FDA drug shortages",
        "authority": [FDA],
        "sources": [source("openFDA drug shortages", f"{OPENFDA}/drug/drugshortages/")],
        "terms": [OPENFDA_TERMS],
        "method": "Grouped by drug from openFDA, which lists each package (NDC) separately. A drug counts as "
        "current if any of its packages is.",
        "limitations": [
            "FDA updates its list every day. Check it before relying on a drug's status.",
            "`eligible_503b` only marks drugs with a current shortage. Section 503B sets 11 conditions for "
            "compounding (21 U.S.C. 353b), and a shortage does not meet them all, so this is not an FDA decision "
            "that a drug may be compounded.",
        ],
        "files": {
            "fda-drug-shortages.csv": (SUMMARY, "One row per drug"),
            "fda-drug-shortages.json": (SUMMARY, "The same drugs with their packages, and totals"),
        },
    },
    {
        "title": "FDA Form 483 citations, fiscal years 2023 to 2025",
        "authority": [FDA],
        "sources": [FORM_483[2023], FORM_483[2024], FORM_483[2025]],
        "terms": [FDA_TERMS],
        "as_of": "2025-12-16",
        "method": "Added up from FDA's yearly spreadsheets: every citation of 21 CFR Part 211 for drugs and Part "
        "820 for devices. `asOf` is the date of the spreadsheet for fiscal year 2025.",
        "limitations": [
            "Citations of other rules, such as Part 803 for devices, are left out. They are 9% of FDA's drug and "
            "device citations for these years.",
            FORM_483_GAPS,
            "A Form 483 lists what an investigator observed. It is not a final FDA decision that a rule was "
            "broken.",
            "Fiscal years run from 1 October to 30 September. Fiscal year 2026 is not included.",
        ],
        "files": {
            "fda-form-483-citations.csv": (SUMMARY, "One row for each rule cited"),
            "fda-form-483-citations.json": (SUMMARY, "The same rows, with Form 483 totals by program area"),
        },
    },
    {
        "title": "FDA warning letters, 2021 to 2026",
        "authority": [FDA],
        "sources": [source("FDA warning letters", WARNING_LETTER_PAGE)],
        "terms": [FDA_TERMS],
        "method": "Taken from FDA's index. The publisher kept letters about drugs, devices, biologics, "
        "compounding and clinical research, and assigned the area and topics.",
        "limitations": [
            "FDA warns that its later contact with a recipient may have changed the regulatory status of the "
            "issues in a letter.",
            YEAR_TO_DATE,
        ],
        "files": {
            "fda-warning-letters-2021-2026.csv": (RECORDS, "One row per letter"),
            "fda-warning-letters-2021-2026.json": (RECORDS, "The same letters, with totals"),
        },
    },
    {
        "title": "FDA registered outsourcing facilities (section 503B)",
        "authority": [FDA],
        "sources": [source("Registered outsourcing facilities", OUTSOURCING_PAGE)],
        "terms": [FDA_TERMS],
        "method": "Copied from FDA's table, without contact names and phone numbers. `dataQualityNote` in the "
        "JSON file lists the values that were corrected.",
        "limitations": [
            "FDA updates its table every week. Check it before relying on an entry.",
            "FDA warns that a Form 483 is not a final agency determination, and that it has not verified "
            "`sterile_from_bulk`, which each facility reports about itself.",
        ],
        "files": {
            "fda-503b-outsourcing-facilities.csv": (RECORDS, "One row per facility"),
            "fda-503b-outsourcing-facilities.json": (RECORDS, "The same facilities, with totals"),
        },
    },
    {
        "title": "FDA recalls by cause, 2023 to 2026",
        "authority": [FDA],
        "sources": [DRUG_RECALLS, DEVICE_RECALLS],
        "terms": [OPENFDA_TERMS],
        "method": "Counted from openFDA. The 16 causes are the publisher's keyword searches of the reason for "
        "each recall.",
        "limitations": [
            RECALL_WARNING,
            RECALL_RECORDS,
            "A record can match several causes, so the causes add up to more than the total.",
            "The search terms are not in this repository, so the counts by cause cannot be reproduced from it.",
            YEAR_TO_DATE,
        ],
        "files": {
            "openfda-recall-causes-2023-2026.csv": (SUMMARY, "One row per cause"),
            "openfda-recall-causes-2023-2026.json": (SUMMARY, "The same causes, with totals by year and class"),
        },
    },
    {
        "title": "Firms with the most FDA recalls, 2023 to 2026",
        "authority": [FDA],
        "sources": [DRUG_RECALLS, DEVICE_RECALLS],
        "terms": [OPENFDA_TERMS],
        "method": "Counted from openFDA by recalling firm.",
        "limitations": [
            RECALL_WARNING,
            RECALL_RECORDS,
            "Two firms' totals include one recall that FDA had not yet classified.",
            YEAR_TO_DATE,
        ],
        "files": {
            "openfda-top-recalling-firms-2023-2026.csv": (SUMMARY, "The 200 firms with the most recalls"),
            "openfda-top-recalling-firms-2023-2026.json": (SUMMARY, "The same firms"),
        },
    },
    {
        "title": "Former 21 CFR Part 820 compared with the QMSR and ISO 13485",
        "authority": [FDA],
        "sources": [QMSR_RULE, FORM_483[2026]],
        "terms": [US_LAW_TERMS, FDA_TERMS],
        "as_of": "2026-12-17",
        "method": "Mapped by the publisher. Each citation count adds up every clause that the row names, from "
        "FDA's spreadsheet for devices. `asOf` is the date of that spreadsheet.",
        "limitations": [
            "A clause named in several rows counts in each of them, so do not add the counts together.",
            "The QMSR took effect on 2 February 2026, so its citations cover about eight months of fiscal year "
            "2026.",
            FORM_483_GAPS,
            "ISO owns the copyright in ISO 13485. These files give its clause numbers, not its text.",
        ],
        "files": {
            "qmsr-iso13485-crosswalk.csv": (REFERENCE, "One row per former section"),
            "qmsr-iso13485-crosswalk.json": (REFERENCE, "The same rows"),
        },
    },
    {
        "title": "EU MDR device classification rules (Annex VIII)",
        "authority": ["European Union", "Medical Device Coordination Group (MDCG)"],
        "sources": [
            source("Regulation (EU) 2017/745, Annex VIII", "https://eur-lex.europa.eu/eli/reg/2017/745/oj"),
            source(
                "MDCG 2021-24, Guidance on classification of medical devices",
                "https://health.ec.europa.eu/system/files/2021-10/mdcg_2021-24_en_0.pdf",
                "Rev.1, April 2026",
            ),
        ],
        "terms": [
            {
                "title": "EUR-Lex legal notice",
                "path": "https://eur-lex.europa.eu/content/legal-notice/legal-notice.html",
                "description": "Legal documents may be reused, commercially or not, unless noted.",
            },
            COMMISSION_TERMS,
        ],
        "as_of": "2026-12-24",
        "method": "Summaries written by the publisher, and checked against both sources on the date in `asOf`.",
        "limitations": [
            "The summaries leave out conditions and exceptions. Use the regulation to classify a device.",
            "MDCG guidance is not legally binding.",
        ],
        "files": {"eu-mdr-2017-745-annex-viii-rules.csv": (REFERENCE, "One row per rule")},
    },
    {
        "title": "EU GMP Annex 11 and draft Annex 22 compared with FDA rules",
        "authority": [COMMISSION, FDA],
        "sources": [
            ANNEX_11,
            source(
                "EU GMP draft Annex 22, Artificial Intelligence",
                "https://health.ec.europa.eu/consultations/stakeholders-consultation-eudralex-volume-4"
                "-good-manufacturing-practice-guidelines-chapter-4-annex_en",
                "Consultation draft, July 2025",
            ),
            PART_11,
            source(
                "FDA guidance on computer software assurance",
                "https://www.fda.gov/media/188844/download",
                "February 2026",
            ),
        ],
        "terms": [COMMISSION_TERMS, US_LAW_TERMS, FDA_TERMS],
        "as_of": "2026-12-24",
        "method": "Mapped by the publisher, and checked against the sources on the date in `asOf`. The "
        "requirements, auditor checks and criticality ratings are the publisher's own wording.",
        "limitations": [
            "Annex 22 was still a draft on 24 December 2026, so its rows are not requirements in force.",
            "A row can go further than the clause it cites. Read the clause before relying on it.",
        ],
        "files": {"eu-gmp-annex-11-draft-annex-22-crosswalk.csv": (REFERENCE, "One row per control")},
    },
    {
        "title": "GxP regulatory clauses",
        "authority": [FDA, COMMISSION],
        "sources": [
            PART_11,
            source("21 CFR Part 211", "https://www.ecfr.gov/current/title-21/chapter-I/subchapter-C/part-211"),
            source(
                "EU GMP Annex 1, Manufacture of Sterile Medicinal Products",
                "https://health.ec.europa.eu/system/files/2022-08/20220825_gmp-an1_en_0.pdf",
                "August 2022",
            ),
            ANNEX_11,
            QMSR_RULE,
            *FORM_483.values(),
        ],
        "terms": [US_LAW_TERMS, FDA_TERMS, COMMISSION_TERMS],
        "method": "Summaries written by the publisher. `primarySourceUrl` links each one to its source, and the "
        "citation counts come from FDA's yearly spreadsheets.",
        "limitations": [
            "The summaries are not legal text. Read the source before relying on one.",
            FORM_483_GAPS,
        ],
        "files": {
            "gxp-regulatory-clauses.csv": (REFERENCE, "One row per clause"),
            "gxp-regulatory-clauses.json": (REFERENCE, "The same clauses"),
        },
    },
    {
        "title": "GxP glossary",
        "authority": [SEAL],
        "sources": [
            source("Title 21 of the Code of Federal Regulations", "https://www.ecfr.gov/current/title-21"),
            source(
                "EudraLex Volume 4, Good Manufacturing Practice guidelines",
                "https://health.ec.europa.eu/medicinal-products/eudralex/eudralex-volume-4_en",
            ),
        ],
        "terms": [US_LAW_TERMS, COMMISSION_TERMS],
        "method": "Definitions written by the publisher. `regulatoryBasis` names the regulation, guidance or "
        "standard behind each one, which can be other than the two main sources listed here.",
        "limitations": ["The definitions are not legal text. Read the source before relying on one."],
        "files": {
            "gxp-regulatory-glossary.csv": (REFERENCE, "One row per term"),
            "gxp-regulatory-glossary.json": (REFERENCE, "The same terms"),
        },
    },
    {
        "title": "FDA GxP enforcement summary",
        "authority": [FDA],
        "sources": [
            FORM_483[2023],
            FORM_483[2025],
            FORM_483[2026],
            source("FDA warning letters", WARNING_LETTER_PAGE),
            DRUG_RECALLS,
            DEVICE_RECALLS,
            source("Registered outsourcing facilities", OUTSOURCING_PAGE),
        ],
        "terms": [FDA_TERMS, OPENFDA_TERMS],
        "method": "Headline totals from the same sources as the Form 483, warning letter, recall and "
        "outsourcing facility files.",
        "limitations": [
            "`asOf` is the date of the warning letters. The recall and facility totals are as of other days in "
            "November 2026, and the QMSR citations are for fiscal year 2026, which ended on 30 September.",
            FORM_483_GAPS,
            "The recall and warning letter files explain the limits of those figures.",
        ],
        "files": {"2026-fda-gxp-enforcement-summary.json": (SUMMARY, "Totals and rankings")},
    },
]

DATE_FIELDS = ("lastUpdated", "updated", "snapshotDate", "downloaded")
MEDIA_TYPES = {".csv": "text/csv", ".json": "application/json"}


def as_of(dataset: dict, data: Path) -> str:
    """The date in the dataset's own JSON file, or else the one in DATASETS, or else "unknown"."""
    for name in dataset["files"]:
        if name.endswith(".json"):
            document = json.loads((data / name).read_text(encoding="utf-8"))
            for field in DATE_FIELDS:
                if field in document:
                    return document[field]
    return dataset.get("as_of", "unknown")


def build(root: Path = ROOT) -> dict:
    """Describe every file in data/. Stops if DATASETS and the folder don't list the same files."""
    data = root / "data"
    listed = [name for dataset in DATASETS for name in dataset["files"]]
    present = {path.name for path in data.iterdir() if not path.name.startswith(".")}
    problems = [f"data/{name} is listed twice" for name in sorted({n for n in listed if listed.count(n) > 1})]
    problems += [f"data/{name} has no entry" for name in sorted(present - set(listed))]
    problems += [f"data/{name} does not exist" for name in sorted(set(listed) - present)]
    if problems:
        raise SystemExit("Update DATASETS in scripts/provenance.py: " + "; ".join(problems))

    resources = []
    for dataset in DATASETS:
        date = as_of(dataset, data)
        for name, (kind, contents) in dataset["files"].items():
            content = (data / name).read_bytes()
            suffix = Path(name).suffix
            resources.append({
                "name": name,
                "path": f"data/{name}",
                "title": dataset["title"],
                "description": contents,
                "format": suffix[1:],
                "mediatype": MEDIA_TYPES[suffix],
                "encoding": "utf-8",
                "bytes": len(content),
                "hash": "sha256:" + hashlib.sha256(content).hexdigest(),
                "kind": kind,
                "authority": dataset["authority"],
                "sources": dataset["sources"],
                "asOf": date,
                "method": dataset["method"],
                "limitations": dataset["limitations"],
                "terms": dataset["terms"],
            })
    return {
        "$schema": "https://datapackage.org/profiles/2.0/datapackage.json",
        "name": "fda-gxp-datasets",
        "title": "FDA, EU and UK GxP regulatory datasets",
        "description": DESCRIPTION,
        "homepage": "https://github.com/opvia/fda-gxp-datasets",
        "licenses": [{
            "name": "CC0-1.0",
            "title": "CC0 1.0 Universal",
            "path": "https://creativecommons.org/publicdomain/zero/1.0/",
        }],
        "contributors": [{"title": SEAL, "path": "https://seal.run", "roles": ["publisher"]}],
        "resources": resources,
    }


def render(root: Path = ROOT) -> str:
    return json.dumps(build(root), indent=2, ensure_ascii=False) + "\n"


def main() -> int:
    text = render()
    (ROOT / DESCRIPTOR).write_bytes(text.encode("utf-8"))
    print(f"Wrote {DESCRIPTOR}: {len(json.loads(text)['resources'])} files.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
