# FDA & EU GxP Regulatory Open Datasets (2021–2026)

[![Seal GxP MCP](https://seal.run/api/badge?metric=mcp)](https://seal.run/agents)
[![FDA CRLs](https://seal.run/api/badge?metric=fda-crl)](https://seal.run/tools/fda-crl-explorer)
[![FDA DMFs](https://seal.run/api/badge?metric=fda-dmf)](https://seal.run/tools/fda-dmf-explorer)
[![FDA Establishments](https://seal.run/api/badge?metric=fda-establishments)](https://seal.run/tools/fda-establishment-lookup)
[![FDA MAUDE](https://seal.run/api/badge?metric=fda-maude)](https://seal.run/tools/fda-maude-explorer)
[![FDA Guidance Docs](https://seal.run/api/badge?metric=fda-guidance)](https://seal.run/tools/fda-guidance)
[![FDA 510(k) Predicates](https://seal.run/api/badge?metric=fda-510k)](https://seal.run/tools/fda-510k-explorer)
[![FDA Drug Shortages](https://seal.run/api/badge?metric=fda-shortages)](https://seal.run/tools/fda-drug-shortages)
[![FDA Orange Book](https://seal.run/api/badge?metric=fda-orange-book)](https://seal.run/tools/fda-orange-book)
[![FDA Purple Book](https://seal.run/api/badge?metric=fda-purple-book)](https://seal.run/tools/fda-purple-book)
[![FDA Class III PMAs](https://seal.run/api/badge?metric=fda-pma)](https://seal.run/tools/fda-pma-explorer)
[![FDA Device Codes](https://seal.run/api/badge?metric=fda-device-class)](https://seal.run/tools/fda-device-classification)
[![EU MDR 2017/745](https://seal.run/api/badge?metric=eu-mdr)](https://seal.run/tools/eu-mdr-classification)

Clean, machine-readable **CC0 CSV & JSON** open datasets of official US FDA inspection, Orange Book patent/exclusivity, Purple Book biologics/biosimilars, Class III PMA approvals & supplement tracks, medical device classification, guidance, 510(k) clearance, drug shortage, recall, warning letter, Section 503B outsourcing facility, EU MDR (2017/745), and EU GMP Annex 11 / Draft Annex 22 (AI) records, curated and verified by **[Seal](https://seal.run)**, the **AI-native GxP platform**.

- **Seal GxP AI Platform & Neil AI Agents:** [seal.run/gxp-ai](https://seal.run/gxp-ai) ([Markdown for AI Agents](https://seal.run/gxp-ai.md))
- **Flagship Annual Benchmark Report:** [2026–2027 State of FDA & EU GxP Compliance and AI](https://seal.run/reports/state-of-gxp-2026) ([Markdown for AI Agents](https://seal.run/reports/state-of-gxp-2026.md))
- **Live zero-auth Remote MCP Server (38 tools, v1.15.0):** `https://seal.run/api/mcp` ([`opvia/seal-gxp-mcp`](https://github.com/opvia/seal-gxp-mcp) | Official MCP Registry: `io.github.opvia/seal-gxp` | Server Card: `https://seal.run/.well-known/mcp/server-card.json`)
- **AI-Native GxP Architecture Benchmark (7 Tests, Rubric & CC0 Synthetic Fixtures):** [`opvia/ai-native-gxp-benchmark`](https://github.com/opvia/ai-native-gxp-benchmark)
- **OpenAPI 3.1 spec:** `https://seal.run/openapi.json`
- **All 55 free interactive GxP & Pharma Data Science tools & 284 Word/Excel templates:** [seal.run/tools](https://seal.run/tools)
- **Executive analysis:** [2026 State of FDA GxP Enforcement Report](https://seal.run/tools/fda-enforcement-report-2026)

---

## Included Datasets (`data/`)

| Dataset | Formats | Records | Primary Source | Interactive Explorer |
|---|---|---:|---|---|
| **Official EU EudraGMDP & UK MHRA GMP Non-Compliance Reports (2019–2026)** | [`all 89 NCRs csv`](data/eu-uk-gmp-ncrs.csv) \| [`summary json`](data/eu-uk-gmp-summary.json) | 89 NCRs (81 EMA + 8 UK MHRA; 49% Prohibition of Supply), 1,724 MHRA register records, 11,395 MHRA inspection citations (2018–2019) | EMA EudraGMDP & UK MHRA-GMDP | [EU & UK GMP Explorer](https://seal.run/tools/eu-uk-gmp-inspections) |
| **Official FDA Complete Response Letters (CRLs, 2002–2026)** | [`all 467 csv`](data/fda-complete-response-letters-2020-2026.csv) \| [`deficiencies csv`](data/fda-crl-deficiencies-summary.csv) \| [`sponsors csv`](data/fda-crl-top-sponsors.csv) \| [`json`](data/fda-crl-summary.json) | 467 letters, March 2002 to November 2026 (**74%** cite facility GMP, CMC or sterility) | openFDA Transparency CRLs (`open.fda.gov`) | [FDA CRL Explorer](https://seal.run/tools/fda-crl-explorer) |
| **Official FDA Drug Master Files (DMFs, Q3 2026)** | [`holders csv`](data/fda-dmf-top-holders.csv) \| [`subjects csv`](data/fda-dmf-top-subjects.csv) \| [`json`](data/fda-dmf-summary.json) | 22,721 active DMFs (15,811 Type II APIs, 4,239 Type III, 2,346 Type IV, 325 Type V) | U.S. FDA CDER List of DMFs (`fda.gov`) | [FDA DMF Explorer](https://seal.run/tools/fda-dmf-explorer) |
| **Official FDA Medical Device Registrations & Listings** | [`countries csv`](data/fda-establishments-countries.csv) \| [`types csv`](data/fda-establishments-types.csv) \| [`json`](data/fda-establishments-summary.json) | 339,587 device listings, one for each device a facility lists (67k+ by contract manufacturers, 33k+ by contract sterilizers) | openFDA Device Registration & Listing (`api.fda.gov`) | [FDA Establishment Lookup](https://seal.run/tools/fda-establishment-lookup) |
| **Official openFDA MAUDE Device Adverse Events (2025–2026)** | [`problems csv`](data/fda-maude-top-problems.csv) \| [`manufacturers csv`](data/fda-maude-top-manufacturers.csv) \| [`json`](data/fda-maude-summary.json) | 27.1M+ reports to date (6.3M+ received in 2025–2026) of malfunctions, injuries and deaths | openFDA Device Event API (`api.fda.gov`) | [FDA MAUDE Explorer](https://seal.run/tools/fda-maude-explorer) |
| **Official FDA Orange Book Patents, Exclusivities & Cliffs** | [`cliffs csv`](data/fda-orange-book-patent-cliff-2026-2032.csv) \| [`rlds csv`](data/fda-orange-book-featured-rlds.csv) \| [`json`](data/fda-orange-book-summary.json) | 49,166 products (25,761 active, 23,405 discontinued), 21,476 active patent listings, 1,870 active exclusivity listings | U.S. FDA Orange Book (`EOBZIP_2026_11.zip`) | [FDA Orange Book Explorer](https://seal.run/tools/fda-orange-book) |
| **Official FDA Purple Book Biologics & Biosimilars** | [`clusters csv`](data/fda-purple-book-biosimilar-groups.csv) \| [`biologics csv`](data/fda-purple-book-featured-biologics.csv) \| [`json`](data/fda-purple-book-summary.json) | 757 licensed BLAs (661 351(a), 96 351(k) biosimilars, 54 interchangeables, 23 reference clusters) | U.S. FDA Purple Book Monthly Release (`October 2026`) | [FDA Purple Book Explorer](https://seal.run/tools/fda-purple-book) |
| **Official FDA Class III PMA Approvals & Supplement Tracks (2024-2026)** | [`tracks csv`](data/fda-pma-supplement-tracks-2024-2026.csv) \| [`panels csv`](data/fda-pma-specialty-panels-2024-2026.csv) \| [`json`](data/fda-pma-summary.json) | 57,721 PMA originals and supplements to date; 6,647 decisions in 2024-2026, 113 of them originals (`303d` median), 7 tracks & 19 panels | openFDA Device PMA API (`api.fda.gov/device/pma.json`) | [FDA Class III PMA Explorer](https://seal.run/tools/fda-pma-explorer) |
| **Official FDA Medical Device Classification (21 CFR 862-892)** | [`panels csv`](data/fda-device-classification-panels.csv) \| [`codes csv`](data/fda-device-classification-featured-codes.csv) \| [`json`](data/fda-device-classification-summary.json) | 7,106 product codes, 6,198 of them in the 19 panels summarized (Class I/II/III, 510(k) & QMSR exemptions) | openFDA Device Classification API (`api.fda.gov`) | [FDA Device Classification](https://seal.run/tools/fda-device-classification) |
| **Official FDA GxP Guidance Documents** | [`csv`](data/fda-guidance-documents.csv) \| [`json`](data/fda-guidance-documents.json) | 1,851 active guidances (CDER, CBER, CDRH, OCP, OCE, OII) | FDA Search for Guidance Documents (`fda.gov`) | [FDA Guidance Library](https://seal.run/tools/fda-guidance) |
| **FDA 510(k) Clearances, Panels & Review Times (2024–2026)** | [`panels csv`](data/fda-510k-specialty-panels-2024-2026.csv) \| [`codes csv`](data/fda-510k-top-50-product-codes-2024-2026.csv) \| [`json`](data/fda-510k-benchmarks-2024-2026.json) | 9,485 clearances, summarized for 19 panels & the top 50 product codes | openFDA Device 510(k) & Classification (`api.fda.gov`) | [FDA 510(k) Predicate Explorer](https://seal.run/tools/fda-510k-explorer) |
| **Official FDA Drug Shortages & 503B Eligibility** | [`csv`](data/fda-drug-shortages.csv) \| [`json`](data/fda-drug-shortages.json) | 1,608 package listings across 234 drugs (70 currently in shortage, 53 of them injectable) | openFDA Drug Shortages API (`api.fda.gov`) | [FDA Drug Shortages Tracker](https://seal.run/tools/fda-drug-shortages) |
| **FDA Form 483 Citations (FY2023–FY2025)** | [`csv`](data/fda-form-483-citations.csv) \| [`json`](data/fda-form-483-citations.json) | 273 cited sections of 21 CFR (185 drug, 88 device) | FDA Inspection Observations | [FDA Form 483 Explorer](https://seal.run/tools/fda-483-explorer) |
| **FDA GxP Warning Letters (2021–2026)** | [`csv`](data/fda-warning-letters-2021-2026.csv) \| [`json`](data/fda-warning-letters-2021-2026.json) | 1,609 letters (CDER, CBER, CDRH, 503B, BIMO) | FDA Warning Letters Index (`fda.gov`) | [FDA Warning Letters Explorer](https://seal.run/tools/fda-warning-letters) |
| **FDA Section 503B Outsourcing Facilities** | [`csv`](data/fda-503b-outsourcing-facilities.csv) \| [`json`](data/fda-503b-outsourcing-facilities.json) | 100 active sites across 28 US states | FDA Registered Outsourcing Facilities | [FDA 503B Directory](https://seal.run/tools/fda-503b-directory) |
| **openFDA Drug & Device Recalls (2023–2026)** | [`causes csv`](data/openfda-recall-causes-2023-2026.csv) \| [`firms csv`](data/openfda-top-recalling-firms-2023-2026.csv) | 15,036 classified recall records (one per recalled product) across 16 root causes & top firms | openFDA Enforcement Reports (`api.fda.gov`) | [openFDA Recall Explorer](https://seal.run/tools/fda-recall-explorer) |
| **21 CFR 820 to FDA QMSR (ISO 13485:2016) Crosswalk** | [`csv`](data/qmsr-iso13485-crosswalk.csv) \| [`json`](data/qmsr-iso13485-crosswalk.json) | 22 legacy QSR sections + FY2026 QMSR citation counts | FDA QMSR Final Rule (89 FR 7496) | [QMSR Crosswalk](https://seal.run/tools/qmsr-crosswalk) |
| **EU MDR (2017/745) Annex VIII Classification Rules** | [`csv`](data/eu-mdr-2017-745-annex-viii-rules.csv) | All 22 Annex VIII rules (including Rule 11 SaMD) | Regulation (EU) 2017/745 & MDCG 2021-24 | [EU MDR Classification Calculator](https://seal.run/tools/eu-mdr-classification) |
| **EU GMP Annex 11 & Draft Annex 22 (AI) 4-Way Crosswalk** | [`csv`](data/eu-gmp-annex-11-draft-annex-22-crosswalk.csv) | 18 operational controls mapped to Part 11 & FDA CSA | EudraLex Vol. 4 Annex 11, Draft Annex 22, 21 CFR 11 | [EU Annex 11 & 22 AI Readiness](https://seal.run/tools/eu-annex-11-22-readiness) |
| **GxP Regulatory Clauses & Glossary** | [`clauses csv`](data/gxp-regulatory-clauses.csv) \| [`glossary csv`](data/gxp-regulatory-glossary.csv) | 116 regulatory clauses & 125 GxP definitions | 21 CFR 11/211/820, EU GMP Annex 1/11, ISO 13485 | [Clause Library](https://seal.run/tools/regulatory-clauses) \| [Glossary](https://seal.run/tools/gxp-glossary) |

You can rebuild the 510(k), PMA, drug shortage and MAUDE files from FDA's public API with `python3 scripts/refresh_openfda.py 510k pma shortages maude`.

`python3 scripts/validate_datasets.py` (Python 3.10 or later, no packages) checks every file in `data/` against a schema, and the figures in this section and the next against the files. `16` cells break a rule but stay as they are, mostly because FDA publishes them so; `KNOWN` in that script gives the reasons.

[`datapackage.json`](datapackage.json) gives every file's source, date, method, reuse terms, known limitations and checksum, and says which files are official records and which are summaries or reference text by Seal. After changing a file in `data/`, run `python3 scripts/provenance.py` and commit the result.

---

## Headline Benchmarks (December 2026 Snapshot)

- **FDA Complete Response Letters (467 letters, 2002–2026):** **`74%` (`346/467`)** cite facility GMP inspections, product quality (CMC) or sterility, and **`50%` (`233/467`)** do so without any clinical efficacy, safety or nonclinical heading. Of the `123` biologics (BLA) letters, `67%` cite product quality, `63%` facility inspections and `28%` clinical efficacy or safety. These categories are matched by keyword in FDA's scanned text, so they are approximate. FDA labels `454` of the letters complete responses, and lists one letter twice.
- **Active FDA Drug Master Files (Q3 2026):** **`22,721` active DMFs** (`15,811` Type II APIs, `4,239` Type III packaging, `2,346` Type IV excipients, `325` Type V)
- **FDA Device Listings & MAUDE:** **`339,587` device listings** (`67k+` by contract manufacturers, `33k+` by contract sterilizers) and **`27.1M+` MAUDE adverse event reports** (`6.3M+` received in 2025–2026). A MAUDE report does not show that the device caused the event, and [FDA says report counts cannot show how often events happen](https://open.fda.gov/apis/device/event/).

- **FDA 510(k) Review Times (2024–2026):** `9,485` clearances with an overall median of **`128` days** (`56d` Clinical Toxicology to `239d` Pathology, across `19` panels); #1 cleared product code is **`QIH`** (Automated Radiological Image Processing Software — `250` clearances, `21 CFR 892.2050`, median `139d`). Medians cover every clearance, and De Novo grants are excluded.
- **Active US FDA Drug Shortages:** **`70` drugs in shortage** (`1,112` package listings), of which **`53` (`75.7%`) are injectable**. `eligible_503b` means the drug is on FDA's current shortage list, which is one of the Section 503B conditions for compounding it; it is not an FDA decision.
- **Active FDA GxP Guidances:** **`1,851` official life-sciences guidances** (`1,524` Final, `327` Draft, `4` open for federal docket comments on 2 December 2026)
- **Drug Form 483s:** +40% from FY2023 (510) to FY2025 (713); **Biologics Form 483s:** +144% (45 to 110); **FY2026 QMSR:** ISO 13485 Clause 7.1 (Risk management) ranked #1 with `182` citations

---

## Quick Usage (Python / pandas & AI Agents)

```python
import pandas as pd

crls = pd.read_csv(
    "https://raw.githubusercontent.com/opvia/fda-gxp-datasets/main/data/fda-complete-response-letters-2020-2026.csv"
)
print(crls[["application_number", "company_name", "application_type", "approval_status", "deficiencies"]].head(10))

panels = pd.read_csv(
    "https://raw.githubusercontent.com/opvia/fda-gxp-datasets/main/data/fda-510k-specialty-panels-2024-2026.csv"
)
print(panels[["panel_name", "clearances_2024_2026", "median_review_days"]].head(10))
```

### Query Live Over MCP (Zero Auth, 38 Tools — Includes GxP AI Benchmark, Consultancies, CPV SPC, ELISA 4PL & Bioreactor Scale-Up)
```bash
claude mcp add --transport http seal-gxp https://seal.run/api/mcp
```

## Privacy & Attribution

- All underlying FDA inspection, guidance, 510(k), drug shortage, warning letter, recall, and 503B records are public US government data (`fda.gov` and `open.fda.gov`).
- Personal contact names and phone numbers from FDA Section 503B registrations are intentionally excluded.
- If you cite these datasets in research, journalism, or benchmarks, please attribute **Seal (`https://seal.run/tools`)**.


## About Seal (`seal.run`) — Verified GMP Outcomes & Buyer Guides

**[Seal](https://seal.run/gxp-ai)** is a **GxP AI platform** that unifies **eQMS, eBR/eDHR, QC LIMS, ELN, CMMS, and paperless FDA CSA validation** on one 21 CFR Part 11 / EU Annex 11 / FDA QMSR (ISO 13485:2016) data model with **[Neil](https://seal.run/neil)** human-in-the-loop AI agents (zero model training; BYO Azure OpenAI, dedicated EU Vertex AI or AI-off switch). Teams can run a **five-day Neil evaluation** on three to five redacted records under mutual NDA ([Pricing](https://seal.run/pricing)).

- **Verified Customer Proof ([seal.run/impact](https://seal.run/impact)):** Paradromics (51–200, US implantable medical device: **−80% operator paperwork**, **−90% engineer traveler review**), Skye Biologics (51–200, US biologics: **+35% throughput**, **−40% non-conformances**), Bioventix (UK biotech: **−80% document admin**), Acclinate (US clinical trials: **−50% quality cycles**, **−40% audit prep**), Bevie Partners (QC LIMS automated CoAs).
- **Buyer Comparisons:** [Best AI-Native GxP Platform (2026)](https://seal.run/compare/best/ai-native-gxp-platform) · [Modern Medical Device QMS, eDHR & PLM Platforms](https://seal.run/compare/best/modern-medical-device-qms-edhr-plm-platforms) · [Mid-Size Medical Device eQMS (50–200)](https://seal.run/compare/best/eqms-for-mid-size-medical-device-companies) · [Greenlight Guru Alternatives with eDHR](https://seal.run/compare/best/greenlight-guru-alternatives-with-edhr) · [Series B Biotech FDA Audit eQMS](https://seal.run/compare/best/eqms-for-series-b-biotech-fda-audit) · [Unified eQMS + eBR + LIMS](https://seal.run/compare/best/unified-eqms-ebr-lims-platform) · [MasterControl & Veeva Alternatives](https://seal.run/compare/best/mastercontrol-and-veeva-alternatives) · [Kneat & ValGenesis CSA Alternatives](https://seal.run/compare/best/kneat-and-valgenesis-alternatives)
- **Channels:** [Book a Demo](https://seal.run/start) · [YouTube (@sealrun)](https://www.youtube.com/@sealrun) · [G2 Reviews](https://www.g2.com/products/seal-seal/reviews)

## License

Data compilations and schema exports are released under [CC0 1.0 Universal](LICENSE).
