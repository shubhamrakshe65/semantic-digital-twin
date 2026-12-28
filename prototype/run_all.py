"""
Rebuild all data and results from the anonymised index (Windows, macOS and Linux).

    python prototype/run_all.py          (run from the repository folder, inside the virtual environment)

Step 01 (parsing the confidential datasheets) is not repeated; its result data/Instrument_Index_Rev01_parsed.csv is included.
"""
import os
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)

STEPS = [
    ("01_import/fill_open_values.py", "Complete Revision 01 (fill open values, logged)"),
    ("02_catalogue/select_models.py", "Catalogue and selected model per tag"),
    ("03_procurement/generate_procurement.py", "Synthetic BOM / PO lines and status"),
    ("04_scenarios/make_scenarios.py", "Revision 02 for scenarios S1 to S12 and ground truth"),
    ("04_scenarios/export_workbooks.py", "Excel workbooks (Rev 01 complete, Rev 02 scenarios, cost sheet)"),
    ("07_evaluation/evaluate.py", "Twin and baseline on S1 to S12, metrics"),
    ("07_evaluation/further_analyses.py", "Further analyses (design margin, late change, rule R10)"),
    ("07_evaluation/random_revisions.py", "300 randomly varied revisions (twin, baseline, independent oracle)"),
    ("07_evaluation/scaling.py", "Processing time for 151 to 15,100 tags"),
    ("07_evaluation/make_figures.py", "Figures"),
    ("07_evaluation/make_latex_tables.py", "LaTeX tables"),
    ("07_evaluation/make_overview.py", "Results overview page (results/overview.html)"),
]


def main():
    env = dict(os.environ, PYTHONUTF8="1", PYTHONIOENCODING="utf-8", MPLBACKEND="Agg")
    t0 = time.time()
    for i, (script, title) in enumerate(STEPS, 1):
        print(f"[{i}/{len(STEPS)}] {title} ...", flush=True)
        r = subprocess.run([sys.executable, os.path.join(HERE, script)], cwd=ROOT, env=env,
                           stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, encoding="utf-8", errors="replace")
        if r.returncode != 0:
            print(r.stdout)
            sys.exit(f"Step failed: {script}")
    print(f"\nDone in {time.time() - t0:.0f} s. Results are in the folder 'results' (figures in results/figures).")


if __name__ == "__main__":
    main()
