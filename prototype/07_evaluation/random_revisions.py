"""
Randomly varied revisions: robustness test of the twin and the baseline beyond the twelve designed scenarios.

Each random revision changes 1-12 randomly chosen tags of Revision 01. Each chosen tag receives 1-3 randomly
chosen changes, and the new values are drawn from wide ranges that are NOT placed relative to the limits of the
selected model (unlike scenarios S1-S12). With a small probability, one tag is deleted.

The expected result of every revision is computed by an independent oracle (below). The oracle is written
separately from sdt/rules.py and does not import it. It implements the selection criteria as documented in the
thesis (Table "Engineering Rules"), plus the accuracy requirement, which a real engineer would also check but
which is outside the evaluated rule set R1-R9. The oracle therefore tests whether the implementation behaves
correctly on many unplanned combinations and value positions; it does not validate the rules themselves.

Outputs (results/):
    random_revisions.csv          one row per random revision (twin and baseline metrics)
    random_revisions_summary.csv  pooled metrics
"""
import os
import random
import re
import statistics
import sys

import pandas as pd

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "06_baseline"))
from sdt import config, twin  # noqa: E402
import baseline  # noqa: E402

N_REVISIONS = 300
SEED = config.SEED + 1          # different stream from the scenario generator
CHANGE_TYPES = ["design_pressure", "design_temp", "range", "sour", "sil", "gas_group", "zone", "material",
                "accuracy", "editorial"]

# ---------------------------------------------------------------- independent oracle
MATERIAL = {"SS316": "316L", "SS316L": "316L", "316L": "316L", "Hastelloy C276": "C276", "C276": "C276"}
GAS_RANK = {"IIA": 1, "IIB": 2, "IIA&IIB": 2, "IIC": 3}


def _f(v):
    try:
        return float(v) if str(v).strip() != "" else None
    except ValueError:
        return None


def _pct(v):
    m = re.search(r"(\d+(?:\.\d+)?)", str(v or ""))
    return float(m.group(1)) if m else None


def _size_class(text):
    size = re.search(r'([0-9][0-9 /]*")', str(text))
    cls = re.search(r'(\d+)\s*#|Cl\.?\s*(\d+)|Class\s*(\d+)', str(text))
    return (size.group(1).strip() if size else None, next((g for g in cls.groups() if g), None) if cls else None)


def _connection_ok(tag, m):
    if m["Family_Type"] == "seal":
        return (tag["Has_Diaphragm_Seal"] == "Y" and "Flanged" in tag["Process_Connection"]
                and _size_class(tag["Seal_Size_Rating_Face"]) == _size_class(m["Process_Connection"]))
    return tag["Has_Diaphragm_Seal"] != "Y" and tag["Process_Connection"] == m["Process_Connection"]


def oracle_unsuitable(tag, m):
    """reasons why the requirement row `tag` is not met by catalogue model `m` (empty list = suitable)"""
    why = []
    dp, dt = _f(tag["Design_Pressure_Max_barg"]), _f(tag["Design_Temp_Max_C"])
    rmin, rmax = _f(tag["Range_Min_barg"]) or 0.0, _f(tag["Range_Max_barg"])
    if dp is not None and dp > m["MWP_bar"]:
        why.append("pressure")
    if dp is not None and dp * 1.1 > m["OPL_bar"]:
        why.append("overpressure")
    if rmax is not None and (rmax > m["URL_bar"] or rmin < m["LRL_bar"]):
        why.append("range")
    remote = tag["Has_Diaphragm_Seal"] != "Y" and tag["Manifold"] != ""
    if not remote and dt is not None and not (m["Temp_Min_C"] <= dt <= m["Temp_Max_C"]):
        why.append("temperature")
    if not _connection_ok(tag, m):
        why.append("connection")
    if tag["Sour_Service"] == "Y" and m["NACE_Compliant"] != "Y":
        why.append("sour")
    need = MATERIAL.get(tag["Wetted_Material"], tag["Wetted_Material"])
    if need not in str(m["Satisfies"]).split(";"):
        why.append("material")
    zone = int(_f(tag["Hazardous_Area_Zone"]) or 0)
    if zone < int(m["Ex_Zone_Min"]) or GAS_RANK.get(tag["Gas_Group"], 9) > GAS_RANK.get(m["Gas_Group"], 0):
        why.append("ex")
    if int(_f(tag["SIL_Required"]) or 0) > int(float(m["SIL_Capability"])):
        why.append("sil")
    need_acc, have_acc = _pct(tag["Accuracy"]), _pct(m["Accuracy"])
    if need_acc is not None and have_acc is not None and have_acc > need_acc:
        why.append("accuracy")          # outside R1-R9
    return why


def oracle_relevant(a, b):
    """tags whose engineering content differs (own comparison, numeric tolerance 0.01 %)"""
    out = set()
    for t in a.index.intersection(b.index):
        for f in config.ENGINEERING_FIELDS:
            u, v = a.at[t, f], b.at[t, f]
            nu, nv = _f(u), _f(v)
            if nu is not None and nv is not None:
                if abs(nu - nv) > 1e-4 * max(abs(nu), abs(nv), 1e-9):
                    out.add(t)
            elif str(u).strip() != str(v).strip():
                out.add(t)
    return out


# ---------------------------------------------------------------- random revision
def make_revision(rev01, rng):
    df = rev01.copy().set_index("Tag_No")
    tags = rng.sample(sorted(df.index), rng.randint(1, 12))
    log = []
    for t in tags:
        for kind in rng.sample(CHANGE_TYPES, rng.randint(1, 3)):
            if kind == "design_pressure" and _f(df.at[t, "Design_Pressure_Max_barg"]):
                df.at[t, "Design_Pressure_Max_barg"] = f"{_f(df.at[t, 'Design_Pressure_Max_barg']) * rng.uniform(0.5, 2.0):.4f}"
            elif kind == "design_temp" and _f(df.at[t, "Design_Temp_Max_C"]) is not None:
                df.at[t, "Design_Temp_Max_C"] = f"{_f(df.at[t, 'Design_Temp_Max_C']) + rng.uniform(-30, 150):.1f}"
            elif kind == "range" and _f(df.at[t, "Range_Max_barg"]):
                df.at[t, "Range_Max_barg"] = f"{_f(df.at[t, 'Range_Max_barg']) * rng.uniform(0.5, 2.0):.4f}"
            elif kind == "sour":
                df.at[t, "Sour_Service"] = "N" if df.at[t, "Sour_Service"] == "Y" else "Y"
            elif kind == "sil":
                df.at[t, "SIL_Required"] = rng.choice(["0", "1", "2", "3"])
            elif kind == "gas_group":
                df.at[t, "Gas_Group"] = rng.choice(["IIA", "IIB", "IIA&IIB", "IIC"])
            elif kind == "zone":
                df.at[t, "Hazardous_Area_Zone"] = rng.choice(["0", "1", "2"])
            elif kind == "material":
                m = rng.choice(["SS316", "SS316L", "Hastelloy C276", "Monel 400"])
                df.at[t, "Wetted_Material"] = m
                df.at[t, "Diaphragm_Material"] = m if df.at[t, "Has_Diaphragm_Seal"] == "Y" else df.at[t, "Diaphragm_Material"]
            elif kind == "accuracy":
                df.at[t, "Accuracy"] = rng.choice(["±0.025%", "±0.04%", "±0.065%", "±0.075%", "±0.1%"])
            elif kind == "editorial":
                e = rng.choice(["service", "note", "unit"])
                if e == "service":
                    df.at[t, "Service"] = str(df.at[t, "Service"]).title()
                elif e == "note":
                    df.at[t, "Special_Conditions"] = (str(df.at[t, "Special_Conditions"]) + " (see note 3)").strip()
                else:
                    v = _f(df.at[t, "Design_Pressure_Max_barg"]) or 0.0
                    df.at[t, "Design_Pressure_Orig"] = f"0 / {v:.3f}"
                    df.at[t, "Design_Pressure_Unit_Orig"] = "bar(g)"
            log.append(kind)
    deleted = []
    if rng.random() < 0.15:
        rest = sorted(set(df.index) - set(tags))
        deleted = [rng.choice(rest)]
        df = df.drop(index=deleted)
    return df.reset_index(), tags, deleted, log


def main():
    rev01 = pd.read_csv(config.INDEX_REV01, dtype=str).fillna("")
    cat, bom, tb = twin.load_frames()
    catd = cat.set_index("Model_ID").to_dict("index")
    info = tb.merge(bom, on="BOM_Line").set_index("Tag_No")
    model_of = dict(zip(rev01.Tag_No, rev01.Selected_Model))
    a = rev01.set_index("Tag_No")
    rng = random.Random(SEED)
    rows = []
    for i in range(1, N_REVISIONS + 1):
        rev02, tags, deleted, log = make_revision(rev01, rng)
        b = rev02.set_index("Tag_No")
        relevant = oracle_relevant(a, b) | set(deleted)
        reasons = {t: oracle_unsuitable(b.loc[t], catd[model_of[t]]) for t in relevant - set(deleted)}
        true_fail = {t for t, w in reasons.items() if w}
        acc_only = {t for t, w in reasons.items() if w == ["accuracy"]}
        pre = {t for t in true_fail if oracle_unsuitable(a.loc[t], catd[model_of[t]])}  # mismatch already at Rev 01
        impacted = true_fail | set(deleted)
        gt_lines = {info.at[t, "BOM_Line"] for t in impacted}
        gt_exp = sum(float(info.at[t, "Unit_Price_EUR"]) * config.STATUS_FACTORS[info.at[t, "Status"]] for t in impacted)

        res = twin.run(rev01, rev02)
        ch = res["checks"]
        flagged = set(ch.Tag_No)
        pred_fail = set(ch.Tag_No[ch.Result == "fail"])
        lines = set(res["lines"].BOM_Line) if len(res["lines"]) else set()
        bl = baseline.run(rev01, rev02, bom, tb)
        bflag, blines = set(bl["flagged"]), set(bl["lines"])
        rows.append({
            "Revision": i, "Tags_Changed": len(tags), "Changes": len(log), "Deleted": len(deleted),
            "Relevant": len(relevant), "True_Fail": len(true_fail), "Accuracy_Only_Fail": len(acc_only),
            "Pre_Existing_Fail": len(pre), "TP": len(pred_fail & true_fail), "FP": len(pred_fail - true_fail), "FN": len(true_fail - pred_fail),
            "FN_Accuracy_Only": len((true_fail - pred_fail) & acc_only),
            "Flagged": len(flagged), "Flagged_Relevant": len(flagged & relevant),
            "B_Flagged": len(bflag), "B_Flagged_Relevant": len(bflag & relevant),
            "GT_Lines": len(gt_lines), "Lines_Found": len(lines), "Lines_Correct": len(lines & gt_lines),
            "B_Lines": len(blines), "B_Lines_Correct": len(blines & gt_lines),
            "GT_Exposure_EUR": gt_exp, "Exposure_EUR": res["exposure_eur"],
            "B_Value_Under_Review_EUR": bl["value_under_review_eur"],
            "Steps": int(ch.Result.isin(["fail", "deleted", "new requirement"]).sum()), "B_Steps": bl["manual_steps"],
        })
    df = pd.DataFrame(rows)
    os.makedirs(config.RESULTS, exist_ok=True)
    df.to_csv(os.path.join(config.RESULTS, "random_revisions.csv"), index=False)

    s = df.sum(numeric_only=True)
    tp_excl = s.TP
    fn_excl = s.FN - s.FN_Accuracy_Only
    exact = (abs(df.Exposure_EUR - df.GT_Exposure_EUR) < 0.01)
    summ = {
        "Revisions": len(df), "Tags_Changed": int(s.Tags_Changed), "Changes": int(s.Changes),
        "Relevant_Tags": int(s.Relevant), "Truly_Unsuitable": int(s.True_Fail),
        "Unsuitable_Accuracy_Only": int(s.Accuracy_Only_Fail), "Unsuitable_Pre_Existing": int(s.Pre_Existing_Fail),
        "Detect_Precision": s.Flagged_Relevant / s.Flagged, "Detect_Recall": s.Flagged_Relevant / s.Relevant,
        "B_Detect_Precision": s.B_Flagged_Relevant / s.B_Flagged, "B_Detect_Recall": s.B_Flagged_Relevant / s.Relevant,
        "Check_TP": int(s.TP), "Check_FP": int(s.FP), "Check_FN": int(s.FN), "Check_FN_Accuracy_Only": int(s.FN_Accuracy_Only),
        "Check_Precision": s.TP / (s.TP + s.FP), "Check_Recall": s.TP / (s.TP + s.FN),
        "Check_Recall_Within_Rules": tp_excl / (tp_excl + fn_excl) if tp_excl + fn_excl else None,
        "Traceability": s.Lines_Correct / s.GT_Lines, "Line_Precision": s.Lines_Correct / s.Lines_Found,
        "B_Traceability": s.B_Lines_Correct / s.GT_Lines, "B_Line_Precision": s.B_Lines_Correct / s.B_Lines,
        "GT_Exposure_EUR": s.GT_Exposure_EUR, "Exposure_EUR": s.Exposure_EUR,
        "Exposure_Dev_Pct": (s.Exposure_EUR - s.GT_Exposure_EUR) / s.GT_Exposure_EUR,
        "Revisions_Exact_Exposure": int(exact.sum()),
        "Revisions_Without_Accuracy_Gap": int((df.Accuracy_Only_Fail == 0).sum()),
        "Exact_Among_Them": int((exact & (df.Accuracy_Only_Fail == 0)).sum()),
        "B_Value_Under_Review_EUR": s.B_Value_Under_Review_EUR,
        "Steps": int(s.Steps), "B_Steps": int(s.B_Steps), "Step_Reduction": 1 - s.Steps / s.B_Steps,
        "Median_Step_Reduction": statistics.median(1 - r.Steps / r.B_Steps for r in df.itertuples() if r.B_Steps),
    }
    pd.Series(summ).to_csv(os.path.join(config.RESULTS, "random_revisions_summary.csv"), header=["Value"])
    for k, v in summ.items():
        print(f"{k:32s} {v:.4f}" if isinstance(v, float) else f"{k:32s} {v}")


if __name__ == "__main__":
    main()
