# Prototype: pipeline steps

| Folder | What it does | Output |
|---|---|---|
| `01_import` | Reads the datasheet PDF (confidential, not included), anonymises it, completes the open values | `data/Instrument_Index_Rev01_parsed.*`, `data/Instrument_Index_Rev01.csv`, `data/Open_Values_Log.csv` |
| `02_catalogue` | Transmitter catalogue from public manufacturer data, model selection per tag (rules R1 to R9) | `data/Transmitter_Catalogue.*`, `Selected_Model` in the index |
| `03_procurement` | Synthetic BOM / PO lines and procurement status (seed 20260412) | `data/Procurement_*` |
| `04_scenarios` | Revision 02 for scenarios S1 to S12 with their ground truth; Excel workbooks | `data/scenarios/`, `data/Datasheets_*.xlsx` |
| `sdt` | The twin: SQLite store, revision comparison, rules, RDF graph and SPARQL, NetworkX, cost exposure | `data/twin.db` |
| `06_baseline` | Document-based baseline (spreadsheet comparison and manual tracing, steps counted) | - |
| `07_evaluation` | Runs twin and baseline on S1 to S12, metrics, sensitivity, further analyses, figures, LaTeX tables | `results/` |
| `08_dashboard` | Streamlit dashboard (scenario or live working file, status-factor sliders, what-if) | - |

Run everything from the repository folder: `python prototype/run_all.py` (or `sh prototype/run_all.sh` on macOS/Linux)

Step 01 needs the confidential datasheets and is therefore not part of the run script; its result,
`data/Instrument_Index_Rev01_parsed.csv`, is included. See `01_import/README.md`.
