# Semantic Digital Twin for Change-Impact Analysis of Pressure Transmitter Specifications

Prototype of the M.Sc. thesis *"A Semantic Digital Twin Framework for Change-Impact Analysis of Pressure Transmitter
Specifications in Oil & Gas EPC Procurement"* (FOM University of Applied Sciences, Essen).

When the engineering specification of an instrument is revised after it has been ordered, the twin answers three questions:

1. **What has changed?** Two revisions of the instrument index are compared field by field. Editorial differences
   (spelling, the same value in another unit) are separated from engineering changes.
2. **Is the ordered model still suitable?** Each changed requirement is checked against the published capabilities
   of the selected transmitter model with rules R1 to R9 (pressure, overpressure, range, temperature, NACE, material,
   process connection, Ex protection and SIL).
3. **Which orders are affected and what is at stake?** Unsuitable and deleted tags are traced through an RDF knowledge
   graph (tag, model, BOM line, purchase order) to the affected order lines. The committed value and the change
   exposure are calculated by procurement status.

## Repository structure

```
prototype/        source code (pipeline steps 01 to 08, the package sdt/ and the tests in tests/)
  sdt/            the twin: config, rules, revision comparison, RDF graph and SPARQL, cost exposure
data/             anonymised Revision 01, catalogue, synthetic procurement data, scenarios S1 to S12
results/          metrics, impact reports per scenario, figures, RDF graph of scenario S12
requirements.txt  Python packages (tested versions)
```

The table in `prototype/README.md` describes each pipeline step.

## Setup

Requires Python 3.12 (3.11 or newer) on Windows, macOS or Linux. Only the datasheet import (step 01) needs macOS.

```bash
python3.12 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt     # Windows: .venv\Scripts\python -m pip install -r requirements.txt
```

## Usage

Rebuild all data, results, figures and tables (about five minutes; the random revisions and the timing runs take
most of it). The main results and figures are then collected in `results/overview.html`:

```bash
.venv/bin/python prototype/run_all.py        # Windows: .venv\Scripts\python prototype\run_all.py
```

Start the dashboard (it opens at http://localhost:8501):

```bash
.venv/bin/python -m streamlit run prototype/08_dashboard/app.py
```

In the dashboard you can:
- choose a scenario;
- choose **Live working file**, then edit and save `data/Instrument_Index_Rev02_working.csv`; the dashboard recalculates within about 3 s;
- change the status factors with the sliders and the What-if tab without changing any file.

Check that the prototype reproduces the thesis results (6 tests, run after `run_all.py`):

```bash
.venv/bin/python -m unittest discover -s prototype/tests -v
```

## Main results (scenarios S1 to S12, pooled)

| Metric | Digital Twin | Document-based baseline |
|---|---|---|
| Change detection precision / recall | 1.00 / 1.00 | 0.92 / 1.00 |
| Unsuitable tags found | 30 of 31 | no technical check |
| Affected order lines traced | 28 of 29 | 29 of 29, plus 15 not affected |
| Change exposure vs. ground truth | EUR 32,020 vs. 33,556 (-4.6 %) | only the value of all traced items |
| Manual steps | 33 | 206 |
| Run time per scenario | median 0.14 s | - |

The one miss is an accuracy change, which no rule in R1 to R9 checks. The optional accuracy rule R10
(`rules.EXTRA_RULES`, off by default) closes this gap; see `results/r10_extension.csv`.

## Data

| File | Origin |
|---|---|
| `data/Instrument_Index_Rev01_parsed.csv` | Real engineering datasheets of 151 pressure transmitters, **anonymised**. Tag, equipment, line and drawing numbers are shortened; project, owner, contractor and document identifiers are removed. |
| `data/Instrument_Index_Rev01.csv`, `data/Open_Values_Log.csv` | The same index with the open values completed by the documented rules F1 to F4; every filled value is logged. The purchase fields filled by F5 to F8 and the complete log are in `data/Datasheets_Rev01_Complete.xlsx`. |
| `data/Transmitter_Catalogue.csv`, `prototype/02_catalogue/*.csv` | Public manufacturer data (Emerson, Yokogawa, Endress+Hauser). The source of each value is given in the `Source` column. |
| `data/Procurement_*`, prices, lead times | **Synthetic**, generated with a fixed seed (20260412). Not real offers of the named manufacturers. |
| `data/scenarios/` | Revision 02 for scenarios S1 to S12 and their ground truth, constructed by the author. |

The original datasheets and the mapping from original to anonymised tags are confidential and not part of this
repository (`data/private_CONFIDENTIAL/` is excluded by `.gitignore`).
