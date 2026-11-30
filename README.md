# FDA GxP Enforcement & Regulatory Open Datasets (2021–2026)

Clean, machine-readable **CSV & JSON** datasets of official US FDA GxP inspection, enforcement, recall, Section 503B outsourcing facility, and medical-device QMSR (ISO 13485:2016) records — curated and verified by **[Seal](https://seal.run)**.

- **Executive analysis & interactive charts:** [2026 State of FDA GxP Enforcement Report](https://seal.run/tools/fda-enforcement-report-2026)
- **Live zero-auth Remote MCP Server (12 tools):** `https://seal.run/api/mcp` ([`opvia/seal-gxp-mcp`](https://github.com/opvia/seal-gxp-mcp) · Official MCP Registry: `io.github.opvia/seal-gxp`)
- **OpenAPI 3.1 spec:** `https://seal.run/openapi.json`
- **All 27 free interactive GxP tools & 269+ Word/Excel templates:** [seal.run/tools](https://seal.run/tools)

---

## Included Datasets (`data/`)

| Dataset | Formats | Records | Primary Source | Interactive Explorer |
|---|---|---:|---|---|
| **FDA Form 483 & Live FY2026 QMSR Citations** | [`csv`](data/fda-form-483-citations.csv) · [`json`](data/fda-form-483-citations.json) | 273 grouped CFR/ISO clauses (FY23–FY26) | FDA Inspection Observations & FDA Data Dashboard | [FDA Form 483 Explorer](https://seal.run/tools/fda-483-explorer) |
| **FDA GxP Warning Letters (2021–2026)** | [`csv`](data/fda-warning-letters-2021-2026.csv) · [`json`](data/fda-warning-letters-2021-2026.json) | 1,608 letters (CDER, CBER, CDRH, 503B, BIMO) | FDA Warning Letters Index (`fda.gov`) | [FDA Warning Letters Explorer](https://seal.run/tools/fda-warning-letters) |
| **FDA Section 503B Outsourcing Facilities** | [`csv`](data/fda-503b-outsourcing-facilities.csv) · [`json`](data/fda-503b-outsourcing-facilities.json) | 100 active sites across 28 US states | FDA Registered Outsourcing Facilities | [FDA 503B Directory](https://seal.run/tools/fda-503b-directory) |
| **openFDA Drug & Device Recall Causes (2023–2026)** | [`csv`](data/openfda-recall-causes-2023-2026.csv) · [`json`](data/openfda-recall-causes-2023-2026.json) | 16 quality root causes (15,036 recalls) | openFDA Enforcement Reports (`api.fda.gov`) | [openFDA Recall Explorer](https://seal.run/tools/fda-recall-explorer) |
| **21 CFR 820 to FDA QMSR (ISO 13485:2016) Crosswalk** | [`csv`](data/qmsr-iso13485-crosswalk.csv) · [`json`](data/qmsr-iso13485-crosswalk.json) | 22 legacy QSR sections + FY26 QMSR counts | FDA QMSR Final Rule (89 FR 7496) | [QMSR Crosswalk](https://seal.run/tools/qmsr-crosswalk) |
| **GxP Regulatory Clauses (Part 11, Annex 11, ISO 13485)** | [`csv`](data/gxp-regulatory-clauses.csv) · [`json`](data/gxp-regulatory-clauses.json) | 56 operational clauses | 21 CFR Part 11, EU GMP Annex 11, ISO 13485 | [Regulatory Clause Reference](https://seal.run/tools/regulatory-clauses) |
| **2026 Enforcement Report Summary** | [`json`](data/2026-fda-gxp-enforcement-summary.json) | All headline benchmarks | Synthesized from all 5 official FDA datasets | [2026 FDA Enforcement Report](https://seal.run/tools/fda-enforcement-report-2026) |

---

## Headline Benchmarks (2026 Snapshot)

- **Drug Form 483s:** +40% from FY2023 (510) to FY2025 (713)
- **Biologics Form 483s:** +144% from FY2023 (45) to FY2025 (110)
- **Medical Device Form 483s:** 720 (FY2023) to 791 (FY2025), transitioning to live **ISO 13485:2016 / QMSR** citations on 2 February 2026
- **Official GxP Warning Letters (2021–2026):** 1,608 tracked letters with direct `fda.gov` links, issuing FDA center, verbatim subject, and closeout status
- **openFDA Drug & Device Recalls (2023–2026):** 15,036 recalls categorized by quality root cause and Class I/II/III severity
- **Section 503B Outsourcing Facilities:** 100 active facilities across 28 states (individual personal contact names and telephone numbers are deliberately omitted)

---

## Quick Usage (Python / pandas & AI Agents)

### Python (`pandas`)
```python
import pandas as pd

wl = pd.read_csv(
    "https://raw.githubusercontent.com/opvia/fda-gxp-datasets/main/data/fda-warning-letters-2021-2026.csv"
)
print(wl.groupby(["area", "has_closeout"]).size())
```

### Query Live Over MCP (Zero Auth)
```bash
claude mcp add --transport http seal-gxp https://seal.run/api/mcp
```

---

## Privacy & Attribution

- All underlying FDA inspection, warning letter, recall, and 503B registration records are public US government data (`fda.gov` and `open.fda.gov`).
- Individual contact names and phone numbers from the FDA Section 503B register are intentionally excluded.
- If you cite these cleaned datasets in research, journalism, or benchmarks, please attribute **Seal (https://seal.run/tools/fda-enforcement-report-2026)**.

## License

Data compilations and schema scripts are released under [CC0 1.0 Universal](LICENSE).
