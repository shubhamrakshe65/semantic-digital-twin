"""
Processing time of the twin and the baseline as the size of the instrument index grows.

The 151 real tags of Revision 01 and the changes of scenario S12 are copied k times (k = 1, 10, 50, 100), each copy
with its own tag numbers (suffix -Cnnn) on the same BOM/PO lines, so that about 151, 1,510, 7,550 and 15,100 tags
are compared with 22, 220, 1,100 and 2,200 changes. The copies are synthetic and serve only to measure how the
processing time grows; they are not new data.

Measured per size (median of REPEATS runs, wall-clock seconds on the evaluation computer):
    twin total (SQLite, comparison, rule check, RDF graph, SPARQL trace, exposure)
    twin without the RDF graph (the same pipeline with the graph and trace switched off)
    baseline script (cell-by-cell comparison and the scripted look-ups)
and the number of manual steps of both methods.

Output: results/scaling.csv
"""
import os
import platform
import statistics
import sys
import time

import pandas as pd

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "06_baseline"))
from sdt import config, twin  # noqa: E402
import baseline  # noqa: E402

FACTORS = [1, 10, 50, 100]
REPEATS = 3


def copies(df, k, col="Tag_No"):
    parts = []
    for i in range(k):
        c = df.copy()
        if i:
            c[col] = c[col] + f"-C{i:03d}"
        parts.append(c)
    return pd.concat(parts, ignore_index=True)


def timed(fn, repeats):
    out, ts = None, []
    for _ in range(repeats):
        t0 = time.perf_counter()
        out = fn()
        ts.append(time.perf_counter() - t0)
    return out, statistics.median(ts)


def main():
    rev01 = pd.read_csv(config.INDEX_REV01, dtype=str).fillna("")
    rev02 = pd.read_csv(os.path.join(config.SCEN, "S12", "Instrument_Index_Rev02.csv"), dtype=str).fillna("")
    cat, bom, tb = twin.load_frames()
    original = twin.load_frames
    db = os.path.join(config.DATA, "twin_scaling.db")
    rows = []
    try:
        for k in FACTORS:
            r1, r2, tbk = copies(rev01, k), copies(rev02, k), copies(tb, k)
            twin.load_frames = lambda tbk=tbk: (cat, bom, tbk)
            res, t_full = timed(lambda: twin.run(r1, r2, db=db), REPEATS)
            _, t_nograph = timed(lambda: twin.run(r1, r2, db=db, with_graph=False), REPEATS)
            bl, t_base = timed(lambda: baseline.run(r1, r2, bom, tbk), REPEATS)
            ch = res["checks"]
            rows.append({"Copies": k, "Tags": len(r1), "Changed_Tags": len(ch), "Failed": int((ch.Result == "fail").sum()),
                         "Twin_s": t_full, "Twin_No_Graph_s": t_nograph, "Graph_Share": 1 - t_nograph / t_full,
                         "Baseline_Script_s": t_base, "Twin_Steps": int(ch.Result.isin(["fail", "deleted", "new requirement"]).sum()),
                         "Baseline_Steps": bl["manual_steps"], "Triples": len(res["graph"]) if res["graph"] is not None else None})
            print(rows[-1], flush=True)
    finally:
        twin.load_frames = original
        if os.path.exists(db):
            os.remove(db)
    df = pd.DataFrame(rows)
    df["Twin_ms_per_Tag"] = df.Twin_s / df.Tags * 1000
    df["Machine"] = f"{platform.system()} {platform.machine()}, Python {platform.python_version()}"
    df.to_csv(os.path.join(config.RESULTS, "scaling.csv"), index=False)
    print(df.drop(columns="Machine").round(4).to_string(index=False))


if __name__ == "__main__":
    main()
