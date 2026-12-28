"""
Further analyses of thesis Section 5.7 (run after evaluate.py).

A1  Design margin of all 151 tags at Revision 01: the smallest increase of the design pressure (in %) and of the
    design temperature (in K) at which the selected model fails a rule (R1, R2 or R4), and the committed value of
    the tags that would fail at a given increase.
A2  Cost of a late change: the exposure of the truly affected BOM/PO lines of every scenario (ground truth) if all of
    them were at one procurement stage, at their actual stage, and one stage later than their actual stage.
A3  Extension test: scenarios S1-S12 re-run with the accuracy rule R10 switched on.

Outputs (results/): margin_per_tag.csv, margin_curve.csv, late_change.csv, r10_extension.csv
"""
import json
import os
import sys

import pandas as pd

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
from sdt import config, rules, twin  # noqa: E402

SCENARIOS = [f"S{i:02d}" for i in range(1, 13)]
STEPS_PCT = range(0, 201)        # design pressure +0 % ... +200 %
STEPS_K = range(0, 301)          # design temperature +0 K ... +300 K


def first_fail(tag, cfg, field, values, rule_set):
    """smallest step at which one of rule_set fails when `field` is replaced by values(step); None if never"""
    base = rules.fnum(tag.get(field))
    if base is None:
        return None
    for step, v in values(base):
        t = dict(tag, **{field: f"{v:.6f}"})
        res = rules.check_rules(t, cfg)
        if any(res[r][0] is False for r in rule_set):
            return step
    return None


def margins(rev01, cat, bom, tb):
    price = dict(zip(bom.BOM_Line, bom.Unit_Price_EUR.astype(float)))
    status = dict(zip(bom.BOM_Line, bom.Status))
    line_of = dict(zip(tb.Tag_No, tb.BOM_Line))
    rows = []
    for tag in rev01.to_dict("records"):
        cfg = dict(cat[tag["Selected_Model"]], Model_ID=tag["Selected_Model"])
        p = first_fail(tag, cfg, "Design_Pressure_Max_barg",
                       lambda b: ((s, b * (1 + s / 100)) for s in STEPS_PCT), ["R1", "R2"])
        r4_applies = rules.check_rules(tag, cfg)["R4"][0] != "n/a"
        t = first_fail(tag, cfg, "Design_Temp_Max_C",
                       lambda b: ((s, b + s) for s in STEPS_K), ["R4"]) if r4_applies else None
        ln = line_of.get(tag["Tag_No"])
        rows.append({"Tag_No": tag["Tag_No"], "Model_ID": tag["Selected_Model"], "Family_Type": cfg["Family_Type"],
                     "Design_Pressure_barg": rules.fnum(tag["Design_Pressure_Max_barg"]), "MWP_bar": float(cfg["MWP_bar"]),
                     "Pressure_Margin_Pct": p, "R4_Applies": r4_applies, "Temp_Margin_K": t,
                     "BOM_Line": ln, "Status": status.get(ln), "Unit_Price_EUR": price.get(ln)})
    m = pd.DataFrame(rows)
    curve = []
    for s in STEPS_PCT:
        hit = m[m.Pressure_Margin_Pct.notna() & (m.Pressure_Margin_Pct <= s)]
        curve.append({"Increase_Pct": s, "Tags_Failing": len(hit), "Committed_EUR": float(hit.Unit_Price_EUR.sum()),
                      "Delivered_or_Mfg_Tags": int(hit.Status.isin(["Delivered", "In manufacturing"]).sum())})
    return m, pd.DataFrame(curve)


def late_change():
    order = config.STATUS_ORDER
    f = config.STATUS_FACTORS
    rows = []
    for s in SCENARIOS:
        gt = json.load(open(os.path.join(config.SCEN, s, "ground_truth.json"), encoding="utf-8"))
        L = gt["affected_lines"]
        com = sum(l["Committed_EUR"] for l in L)
        row = {"Scenario": s, "Lines": len(L), "Committed_EUR": com}
        for st in order:
            row[f"All_{st}"] = com * f[st]
        row["Actual_EUR"] = sum(l["Committed_EUR"] * f[l["Status"]] for l in L)
        row["One_Stage_Later_EUR"] = sum(l["Committed_EUR"] * f[order[min(order.index(l["Status"]) + 1, len(order) - 1)]] for l in L)
        rows.append(row)
    d = pd.DataFrame(rows)
    tot = d.drop(columns="Scenario").sum(numeric_only=True)
    d.loc[len(d)] = {"Scenario": "All", **tot.to_dict()}
    return d


def r10_extension(rev01):
    rows = []
    for flag in (False, True):
        rules.EXTRA_RULES.clear()
        if flag:
            rules.EXTRA_RULES.add("R10")
        tp = fp = fn = gl = fl = 0
        exp = gexp = 0.0
        for s in SCENARIOS:
            rev02 = pd.read_csv(os.path.join(config.SCEN, s, "Instrument_Index_Rev02.csv"), dtype=str).fillna("")
            gt = json.load(open(os.path.join(config.SCEN, s, "ground_truth.json"), encoding="utf-8"))
            res = twin.run(rev01, rev02, db=os.path.join(config.DATA, "twin_r10.db"))
            ch = res["checks"]
            pred = set(ch.Tag_No[ch.Result == "fail"])
            true = set(gt["expected_fail"]) | set(gt["uncovered_fail"])
            tp += len(pred & true); fp += len(pred - true); fn += len(true - pred)
            g = {l["BOM_Line"] for l in gt["affected_lines"]}
            f_ = set(res["lines"].BOM_Line) if len(res["lines"]) else set()
            gl += len(g); fl += len(f_ & g)
            exp += res["exposure_eur"]; gexp += gt["exposure_eur"]
        rows.append({"Rule_Set": "R1-R10" if flag else "R1-R9", "TP": tp, "FP": fp, "FN": fn,
                     "Check_Precision": tp / (tp + fp), "Check_Recall": tp / (tp + fn), "Traceability": fl / gl,
                     "Exposure_EUR": exp, "Exposure_GT_EUR": gexp, "Exposure_Dev_EUR": exp - gexp,
                     "Exposure_Dev_Pct": (exp - gexp) / gexp})
    rules.EXTRA_RULES.clear()
    db = os.path.join(config.DATA, "twin_r10.db")
    if os.path.exists(db):
        os.remove(db)
    return pd.DataFrame(rows)


def main():
    rev01 = pd.read_csv(config.INDEX_REV01, dtype=str).fillna("")
    cat_df, bom, tb = twin.load_frames()
    cat = cat_df.astype(str).set_index("Model_ID").to_dict("index")
    m, curve = margins(rev01, cat, bom, tb)
    m.to_csv(os.path.join(config.RESULTS, "margin_per_tag.csv"), index=False)
    curve.to_csv(os.path.join(config.RESULTS, "margin_curve.csv"), index=False)
    lc = late_change()
    lc.to_csv(os.path.join(config.RESULTS, "late_change.csv"), index=False)
    ext = r10_extension(rev01)
    ext.to_csv(os.path.join(config.RESULTS, "r10_extension.csv"), index=False)

    pd.set_option("display.width", 250)
    print(m.Pressure_Margin_Pct.describe())
    print(curve[curve.Increase_Pct.isin([0, 5, 10, 15, 20, 25, 30, 50, 75, 100, 150, 200])].to_string(index=False))
    print("never fail within +200 %:", int(m.Pressure_Margin_Pct.isna().sum()))
    print("R4 applies:", int(m.R4_Applies.sum()), "temp margin:", m.Temp_Margin_K.describe().round(1).to_dict())
    print(lc.round(1).to_string(index=False))
    print(ext.round(4).to_string(index=False))


if __name__ == "__main__":
    main()
