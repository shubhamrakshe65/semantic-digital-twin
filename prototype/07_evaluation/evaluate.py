"""
Run the prototype and the baseline on scenarios S1-S12 and compute the metrics of thesis Table "Evaluation Metrics".

Outputs (results/):
    metrics_per_scenario.csv      prototype metrics per scenario (+ pooled row)
    baseline_comparison.csv       baseline vs prototype (pooled and per scenario)
    confusion_matrix.csv          technical check, pooled
    Sxx/impact_report.xlsx        impact report of the prototype per scenario (checks, lines)
    sensitivity_S12.csv           exposure when each status factor is varied by +-50 %
    twin_graph_S12.ttl            RDF graph (Turtle) of scenario S12
"""
import json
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

REPEATS = 5
SCENARIOS = [f"S{i:02d}" for i in range(1, 13)]


def ratio(a, b):
    return a / b if b else None


def main():
    os.makedirs(config.RESULTS, exist_ok=True)
    rev01 = pd.read_csv(config.INDEX_REV01, dtype=str).fillna("")
    cat, bom, tb = twin.load_frames()
    rows, brows, conf = [], [], {"TP": 0, "FP": 0, "FN": 0, "TN": 0}
    pooled = {k: 0 for k in ["F", "R", "FR", "P", "T", "PT", "GL", "FL", "bF", "bFR", "bGL", "bFL", "steps", "bsteps", "gt_exp", "exp",
                             "b_over"]}
    for s in SCENARIOS:
        rev02 = pd.read_csv(os.path.join(config.SCEN, s, "Instrument_Index_Rev02.csv"), dtype=str).fillna("")
        gt = json.load(open(os.path.join(config.SCEN, s, "ground_truth.json"), encoding="utf-8"))
        times = []
        for _ in range(REPEATS):
            t0 = time.perf_counter()
            res = twin.run(rev01, rev02)
            times.append(time.perf_counter() - t0)
        ch = res["checks"]
        flagged = set(ch.Tag_No)
        relevant = set(gt["relevant_changed_tags"])
        pred_fail = set(ch.Tag_No[ch.Result == "fail"])
        true_fail = set(gt["expected_fail"]) | set(gt["uncovered_fail"])
        checked = set(gt["expected_fail"]) | set(gt["expected_pass"]) | set(gt["uncovered_fail"])
        gt_lines = {l["BOM_Line"] for l in gt["affected_lines"]}
        found_lines = set(res["lines"].BOM_Line) if len(res["lines"]) else set()
        steps = int((ch.Result.isin(["fail", "deleted", "new requirement"])).sum())

        conf["TP"] += len(pred_fail & true_fail); conf["FP"] += len(pred_fail - true_fail)
        conf["FN"] += len(true_fail - pred_fail); conf["TN"] += len(checked - pred_fail - true_fail)
        dev = res["exposure_eur"] - gt["exposure_eur"]
        rows.append({
            "Scenario": s, "Title": gt["title"],
            "Detect_Precision": ratio(len(flagged & relevant), len(flagged)), "Detect_Recall": ratio(len(flagged & relevant), len(relevant)),
            "False_Alarms": len(flagged - relevant),
            "Check_Precision": ratio(len(pred_fail & true_fail), len(pred_fail)), "Check_Recall": ratio(len(pred_fail & true_fail), len(true_fail)),
            "Traceability": ratio(len(found_lines & gt_lines), len(gt_lines)),
            "Exposure_GT_EUR": gt["exposure_eur"], "Exposure_EUR": res["exposure_eur"], "Exposure_Dev_EUR": dev,
            "Exposure_Dev_Pct": ratio(dev, gt["exposure_eur"]), "Committed_EUR": res["committed_eur"],
            "Manual_Steps": steps, "Time_s": statistics.median(times),
            "Flagged": len(flagged), "Failed": len(pred_fail), "Lines": len(found_lines),
        })
        b = baseline.run(rev01, rev02, bom, tb)
        bflag = set(b["flagged"])
        blines = set(b["lines"])
        brows.append({"Scenario": s, "B_Detect_Precision": ratio(len(bflag & relevant), len(bflag)),
                      "B_Detect_Recall": ratio(len(bflag & relevant), len(relevant)), "B_False_Alarms": len(bflag - relevant),
                      "B_Traceability": ratio(len(blines & gt_lines), len(gt_lines)), "B_Lines_Traced": len(blines),
                      "B_Lines_Not_Affected": len(blines - gt_lines), "B_Manual_Steps": b["manual_steps"],
                      "B_Value_Under_Review_EUR": b["value_under_review_eur"]})
        for k, v in [("F", len(flagged)), ("R", len(relevant)), ("FR", len(flagged & relevant)), ("P", len(pred_fail)), ("T", len(true_fail)),
                     ("PT", len(pred_fail & true_fail)), ("GL", len(gt_lines)), ("FL", len(found_lines & gt_lines)), ("bF", len(bflag)),
                     ("bFR", len(bflag & relevant)), ("bGL", len(gt_lines)), ("bFL", len(blines & gt_lines)), ("steps", steps),
                     ("bsteps", b["manual_steps"]), ("gt_exp", gt["exposure_eur"]), ("exp", res["exposure_eur"]), ("b_over", len(blines - gt_lines))]:
            pooled[k] += v

        d = os.path.join(config.RESULTS, s)
        os.makedirs(d, exist_ok=True)
        with pd.ExcelWriter(os.path.join(d, "impact_report.xlsx")) as xw:
            ch.to_excel(xw, sheet_name="Rule_Checks", index=False)
            res["lines"].to_excel(xw, sheet_name="Affected_BOM_PO_Lines", index=False)
            pd.DataFrame([{"Committed_EUR": res["committed_eur"], "Exposure_EUR": res["exposure_eur"],
                           "Added_Procurement_EUR": res["added_procurement_eur"], "Editorial_Tags": ", ".join(res["editorial_tags"]),
                           "Time_s": statistics.median(times)}]).to_excel(xw, sheet_name="Summary", index=False)
            b["traced"].to_excel(xw, sheet_name="Baseline_Traced", index=False)
        if s == "S12":
            res["graph"].serialize(os.path.join(config.RESULTS, "twin_graph_S12.ttl"), format="turtle")
            s12 = res

    m = pd.DataFrame(rows)
    m.loc[len(m)] = {"Scenario": "All", "Title": "Pooled S1-S12",
                     "Detect_Precision": ratio(pooled["FR"], pooled["F"]), "Detect_Recall": ratio(pooled["FR"], pooled["R"]),
                     "False_Alarms": int(m.False_Alarms.sum()),
                     "Check_Precision": ratio(pooled["PT"], pooled["P"]), "Check_Recall": ratio(pooled["PT"], pooled["T"]),
                     "Traceability": ratio(pooled["FL"], pooled["GL"]), "Exposure_GT_EUR": pooled["gt_exp"], "Exposure_EUR": pooled["exp"],
                     "Exposure_Dev_EUR": pooled["exp"] - pooled["gt_exp"], "Exposure_Dev_Pct": ratio(pooled["exp"] - pooled["gt_exp"], pooled["gt_exp"]),
                     "Committed_EUR": m.Committed_EUR.sum(), "Manual_Steps": pooled["steps"], "Time_s": m.Time_s.median(),
                     "Flagged": pooled["F"], "Failed": pooled["P"], "Lines": int(m.Lines.sum())}
    m.to_csv(os.path.join(config.RESULTS, "metrics_per_scenario.csv"), index=False)
    bdf = pd.DataFrame(brows)
    bdf.loc[len(bdf)] = {"Scenario": "All", "B_Detect_Precision": ratio(pooled["bFR"], pooled["bF"]), "B_Detect_Recall": ratio(pooled["bFR"], pooled["R"]),
                         "B_False_Alarms": int(bdf.B_False_Alarms.sum()), "B_Traceability": ratio(pooled["bFL"], pooled["bGL"]),
                         "B_Lines_Traced": int(bdf.B_Lines_Traced.sum()), "B_Lines_Not_Affected": pooled["b_over"],
                         "B_Manual_Steps": pooled["bsteps"], "B_Value_Under_Review_EUR": bdf.B_Value_Under_Review_EUR.sum()}
    bdf.merge(m[["Scenario", "Detect_Precision", "Detect_Recall", "False_Alarms", "Traceability", "Manual_Steps", "Exposure_EUR"]],
              on="Scenario").to_csv(os.path.join(config.RESULTS, "baseline_comparison.csv"), index=False)
    pd.DataFrame([conf]).to_csv(os.path.join(config.RESULTS, "confusion_matrix.csv"), index=False)

    # sensitivity of S12 exposure to the status factors (+-50 %, capped at 100 %)
    lines = s12["lines"]
    base = float((lines.Committed_EUR * lines.Status.map(config.STATUS_FACTORS)).sum())
    sens = []
    for st, f in config.STATUS_FACTORS.items():
        lo, hi = f * 0.5, min(f * 1.5, 1.0)
        def tot(x):
            fac = dict(config.STATUS_FACTORS, **{st: x})
            return float((lines.Committed_EUR * lines.Status.map(fac)).sum())
        sens.append({"Status": st, "Factor": f, "Factor_Low": lo, "Factor_High": hi, "Exposure_Base_EUR": base,
                     "Exposure_Low_EUR": tot(lo), "Exposure_High_EUR": tot(hi)})
    pd.DataFrame(sens).to_csv(os.path.join(config.RESULTS, "sensitivity_S12.csv"), index=False)
    by_status = lines.groupby("Status").agg(Lines=("BOM_Line", "count"), Units=("Affected_Qty", "sum"),
                                           Committed_EUR=("Committed_EUR", "sum"), Exposure_EUR=("Exposure_EUR", "sum")).reindex(config.STATUS_ORDER).fillna(0)
    by_status.to_csv(os.path.join(config.RESULTS, "exposure_by_status_S12.csv"))
    with open(os.path.join(config.RESULTS, "environment.txt"), "w", encoding="utf-8") as f:
        f.write(f"{platform.platform()} | {platform.processor()} | Python {platform.python_version()} | repeats {REPEATS}, median\n")

    pd.set_option("display.width", 250)
    print(m.round(3).drop(columns=["Title"]).to_string(index=False))
    print(bdf.round(3).to_string(index=False))
    print(conf)
    print(by_status)
    print(pd.DataFrame(sens).round(1).to_string(index=False))


if __name__ == "__main__":
    main()
