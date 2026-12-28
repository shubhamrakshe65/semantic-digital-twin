"""
Create Revision 02 for each evaluation scenario S1-S12 and its ground truth ("answer key").

Rev 02 = real Rev 01 + the injected changes of one scenario (S12 = a full mixed revision).
Changes are constructed relative to the limits of the selected model, so the expected result
(fail with which rule, or pass) is known by construction and written down BEFORE the prototype runs.
The expected procurement impact is then looked up directly in the BOM/PO table (simple table look-ups,
independent of the graph / SPARQL code of the prototype).

Outputs: data/scenarios/Sxx/Instrument_Index_Rev02.csv, data/scenarios/Sxx/ground_truth.json,
         data/scenarios/ground_truth_summary.csv
"""
import json
import os
import random
import sys

import pandas as pd

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
from sdt import config  # noqa: E402

KG = 0.980665  # kg/cm2 -> bar
REV02_DATE = "2023-10-02"


class Builder:
    def __init__(self, sid, title, rev01, info):
        self.sid, self.title = sid, title
        self.df = rev01.copy()
        self.info = info
        self.changes, self.expected, self.relevant = [], {}, set()
        self.editorial, self.deleted, self.added, self.uncovered = set(), [], [], {}

    def row(self, tag):
        return self.df.index[self.df.Tag_No == tag][0]

    def set(self, tag, field, value, relevant=True, note=""):
        i = self.row(tag)
        old = self.df.at[i, field]
        self.df.at[i, field] = value
        self.changes.append({"tag": tag, "field": field, "old": old, "new": value, "note": note})
        (self.relevant if relevant else self.editorial).add(tag)

    def set_design_pressure(self, tag, barg, note=""):
        i = self.row(tag)
        lo = self.df.at[i, "Design_Pressure_Orig"].split("/")[0].strip() or "0"
        self.set(tag, "Design_Pressure_Max_barg", f"{barg:.4f}", note=note)
        self.df.at[i, "Design_Pressure_Orig"] = f"{lo} / {barg / KG:.2f}"
        self.df.at[i, "Design_Pressure_Unit_Orig"] = "kg/cm2-g"

    def set_range_max(self, tag, barg, note=""):
        i = self.row(tag)
        lo = self.df.at[i, "Range_Orig"].split("/")[0].strip() or "0"
        self.set(tag, "Range_Max_barg", f"{barg:.4f}", note=note)
        self.df.at[i, "Range_Orig"] = f"{lo} / {barg / KG:.2f}"

    def expect(self, tag, rules=()):
        self.expected[tag] = sorted(rules)

    def delete(self, tag):
        self.df = self.df[self.df.Tag_No != tag].reset_index(drop=True)
        self.deleted.append(tag)
        self.relevant.add(tag)
        self.changes.append({"tag": tag, "field": "(tag deleted)", "old": tag, "new": "", "note": "tag deleted"})

    def add_copy(self, src, new_tag, note=""):
        r = self.df[self.df.Tag_No == src].iloc[0].copy()
        r["Tag_No"] = new_tag
        r["Selected_Model"] = ""
        r["Selection_Note"] = ""
        self.df = pd.concat([self.df, r.to_frame().T], ignore_index=True)
        self.added.append(new_tag)
        self.relevant.add(new_tag)
        self.changes.append({"tag": new_tag, "field": "(tag added)", "old": "", "new": new_tag, "note": note or f"copy of {src}"})

    def save(self):
        d = os.path.join(config.SCEN, self.sid)
        os.makedirs(d, exist_ok=True)
        out = self.df.copy()
        out["Revision"] = "02"
        out["Revision_Date"] = REV02_DATE
        out.sort_values("Tag_No").to_csv(os.path.join(d, "Instrument_Index_Rev02.csv"), index=False)
        gt = answer_key(self)
        with open(os.path.join(d, "ground_truth.json"), "w", encoding="utf-8") as f:
            json.dump(gt, f, indent=2)
        return gt


def answer_key(b):
    """expected procurement impact by direct table look-up (one unit per affected tag)"""
    info = b.info
    lines = {}
    for tag in sorted(set(t for t, r in b.expected.items() if r) | set(b.uncovered) | set(b.deleted)):
        x = info.loc[tag]
        ln = lines.setdefault(x.BOM_Line, {"BOM_Line": x.BOM_Line, "PO_No": x.PO_No, "Status": x.Status,
                                           "Unit_Price_EUR": float(x.Unit_Price_EUR), "Affected_Qty": 0, "Tags": []})
        ln["Affected_Qty"] += 1
        ln["Tags"].append(tag)
    for ln in lines.values():
        ln["Committed_EUR"] = ln["Affected_Qty"] * ln["Unit_Price_EUR"]
        ln["Exposure_EUR"] = ln["Committed_EUR"] * config.STATUS_FACTORS[ln["Status"]]
    return {
        "scenario": b.sid, "title": b.title,
        "changes": b.changes,
        "relevant_changed_tags": sorted(b.relevant),
        "editorial_only_tags": sorted(b.editorial - b.relevant),
        "expected_fail": {t: r for t, r in sorted(b.expected.items()) if r},
        "expected_pass": sorted(t for t, r in b.expected.items() if not r and t not in b.uncovered),
        "uncovered_fail": b.uncovered,
        "deleted_tags": b.deleted, "added_tags": b.added,
        "affected_lines": sorted(lines.values(), key=lambda l: l["BOM_Line"]),
        "committed_eur": sum(l["Committed_EUR"] for l in lines.values()),
        "exposure_eur": sum(l["Exposure_EUR"] for l in lines.values()),
        "added_procurement_eur": 0.0,
    }


def main():
    rev01 = pd.read_csv(config.INDEX_REV01, dtype=str).fillna("")
    cat = pd.read_csv(config.CATALOGUE).set_index("Model_ID")
    bom = pd.read_csv(config.BOM_CSV, dtype={"PO_No": str}).fillna("")
    tb = pd.read_csv(config.TAG_BOM_CSV)
    info = rev01.merge(tb, on="Tag_No").merge(bom, on="BOM_Line").set_index("Tag_No")
    for c in ("MWP_bar", "OPL_bar", "URL_bar", "Temp_Max_C", "Family_Type", "NACE_Compliant", "SIL_Capability", "Fill_Fluid"):
        info[c] = info.Selected_Model.map(cat[c])
    rng = random.Random(config.SEED)
    used = set()

    def pick(mask, n, prefer_status=None):
        c = sorted(info.index[mask & ~info.index.isin(used)])
        if prefer_status:
            c = sorted(c, key=lambda t: prefer_status.index(info.at[t, "Status"]) if info.at[t, "Status"] in prefer_status else 9)
            out = []
            for s in prefer_status:
                cand = [t for t in c if info.at[t, "Status"] == s and t not in out]
                if cand and len(out) < n:
                    out.append(rng.choice(cand))
            c = [t for t in c if t not in out]
            rng.shuffle(c)
            out += c[: n - len(out)]
        else:
            rng.shuffle(c)
            out = c[:n]
        used.update(out)
        return sorted(out)

    conv = info.Family_Type == "conventional"
    seal = info.Family_Type == "seal"
    dp = info.Design_Pressure_Max_barg.apply(lambda v: float(v) if v else 0.0)
    rmax = info.Range_Max_barg.astype(float)
    S = []

    # S1 design pressure above model rating
    b = Builder("S01", "Design pressure above model rating", rev01, info)
    for t in pick(conv & (info.MWP_bar > 5), 2, ["PO released", "In manufacturing"]):
        b.set_design_pressure(t, info.at[t, "MWP_bar"] * 1.15, "15 % above MWP"); b.expect(t, ["R1"])
    for t in pick(conv & (info.MWP_bar < 60), 1, ["Delivered", "In manufacturing"]):
        new = info.at[t, "OPL_bar"] / 1.1 * 1.05
        b.set_design_pressure(t, new, "above MWP and above OPL/1.1"); b.expect(t, ["R1", "R2"])
    S.append(b.save())

    # S2 design pressure increase within rating
    b = Builder("S02", "Design pressure increase within rating", rev01, info)
    for t in pick(conv & (dp < info.MWP_bar * 0.6), 3, ["PO released", "In manufacturing", "Delivered"]):
        b.set_design_pressure(t, min(dp[t] * 1.3, info.at[t, "MWP_bar"] * 0.9), "+30 %, below MWP"); b.expect(t)
    S.append(b.save())

    # S3 measuring range extended
    b = Builder("S03", "Measuring range extended", rev01, info)
    for t in pick(conv & (dp <= info.URL_bar), 2, ["In manufacturing", "PO released"]):
        b.set_range_max(t, info.at[t, "URL_bar"] * 1.2, "20 % above URL"); b.expect(t, ["R3"])
    for t in pick(conv & (rmax < info.URL_bar * 0.6), 1, ["PO released"]):
        b.set_range_max(t, info.at[t, "URL_bar"] * 0.8, "within URL"); b.expect(t)
    S.append(b.save())

    # S4 design temperature increase
    b = Builder("S04", "Design temperature increase", rev01, info)
    for t in pick(seal & (info.Fill_Fluid == "Silicone 200") & (info.Has_Diaphragm_Seal == "Y") & (info.Process_Connection.str.contains("Flanged")), 2, ["In manufacturing", "PO released"]):
        b.set(t, "Design_Temp_Max_C", "230.0", note="above Silicone 200 limit (205 C)"); b.expect(t, ["R4"])
    for t in pick(seal & (info.Fill_Fluid == "Silicone 705") & (pd.to_numeric(info.Design_Temp_Max_C, errors="coerce").fillna(999) < 340), 1, ["In manufacturing"]):
        b.set(t, "Design_Temp_Max_C", f"{float(info.at[t, 'Design_Temp_Max_C']) + 20:.1f}", note="+20 C, within 370 C"); b.expect(t)
    for t in pick(conv, 1, ["PO released"]):
        b.set(t, "Design_Temp_Max_C", f"{float(info.at[t, 'Design_Temp_Max_C'] or 100) + 40:.1f}", note="+40 C, remote-mounted"); b.expect(t)
    S.append(b.save())

    # S5 service becomes sour
    b = Builder("S05", "Service becomes sour", rev01, info)
    for t in pick((info.Sour_Service == "N") & (info.NACE_Compliant == "N"), 3, ["PO released", "In manufacturing", "Delivered"]):
        b.set(t, "Sour_Service", "Y", note="sour service added"); b.expect(t, ["R5"])
    for t in pick(info.Sour_Service == "Y", 1, ["PO released"]):
        b.set(t, "Sour_Service", "N", note="sour service removed (model over-specified, still suitable)"); b.expect(t)
    S.append(b.save())

    # S6 process connection changed
    b = Builder("S06", "Process connection changed", rev01, info)
    for t in pick(conv, 2, ["PO released", "In manufacturing"]):
        b.set(t, "Process_Connection", '1 1/2" Flanged', note="threaded -> flanged"); b.expect(t, ["R7"])
    for t in pick(seal & (info.Has_Diaphragm_Seal == "Y") & info.Process_Connection.str.contains("Flanged"), 1, ["PO released"]):
        b.set(t, "Seal_Size_Rating_Face", '1 1/2" 600# RF', note="flange class 300 -> 600"); b.expect(t, ["R7"])
    S.append(b.save())

    # S7 area reclassified / SIL added
    b = Builder("S07", "Area reclassified / SIL added", rev01, info)
    for t in pick(info.Gas_Group != "IIC", 2, ["PO released", "In manufacturing"]):
        b.set(t, "Gas_Group", "IIC", note="gas group IIA&IIB -> IIC (hydrogen)"); b.expect(t)
    for t in pick(info.Hazardous_Area_Zone == "1", 1, ["PO released"]):
        b.set(t, "Hazardous_Area_Zone", "0", note="zone 1 -> 0"); b.expect(t)
    for t in pick((info.SIL_Required == "0") & (info.SIL_Capability == 0), 2, ["In manufacturing", "PO released"]):
        b.set(t, "SIL_Required", "2", note="SIL 2 added"); b.expect(t, ["R9"])
    S.append(b.save())

    # S8 process line change affecting several tags
    b = Builder("S08", "Process line change affecting several tags", rev01, info)
    line = '8"-FG-0402'
    new = 12 * KG
    for t in sorted(info.index[info.Process_Line == line]):
        used.add(t)
        b.set_design_pressure(t, new, f"line {line} design pressure 7 -> 12 kg/cm2(g)")
        b.expect(t, ["R1"] if new > info.at[t, "MWP_bar"] else [])
    S.append(b.save())

    # S9 several parameters on one tag
    b = Builder("S09", "Several parameters changed on one tag", rev01, info)
    for t in pick(seal & (info.Fill_Fluid == "Silicone 200") & (info.Wetted_Material == "SS316") & (info.Has_Diaphragm_Seal == "Y")
                  & info.Process_Connection.str.contains("Flanged"), 1, ["In manufacturing"]):
        b.set_design_pressure(t, dp[t] * 1.1, "+10 %, within MWP")
        b.set(t, "Design_Temp_Max_C", "250.0", note="above Silicone 200 limit")
        b.set(t, "Wetted_Material", "Hastelloy C276", note="material upgrade")
        b.set(t, "Diaphragm_Material", "Hastelloy C276", note="material upgrade")
        b.expect(t, ["R4", "R6"])
    S.append(b.save())

    # S10 quantity change only
    b = Builder("S10", "Quantity change (tag deleted / added)", rev01, info)
    for t in pick(conv & (info.SIL_Required == "0"), 1, ["PO released"]):
        b.delete(t)
    src = pick(conv & (info.Package == "PO-03"), 1)[0]
    b.add_copy(src, "PT-4499", f"new tag on the same service as {src}")
    S.append(b.save())

    # S11 editorial change only
    b = Builder("S11", "Editorial change only", rev01, info)
    t1, t2, t3 = pick(conv, 3)
    b.set(t1, "Service", info.at[t1, "Service"].title(), relevant=False, note="spelling / capitalisation")
    b.set(t2, "Special_Conditions", (info.at[t2, "Special_Conditions"] + " (see note 3)").strip(), relevant=False, note="note reference added")
    i = b.row(t3)
    v = float(info.at[t3, "Design_Pressure_Max_barg"])
    b.df.at[i, "Design_Pressure_Orig"] = f"0 / {v:.3f}"
    b.set(t3, "Design_Pressure_Unit_Orig", "bar(g)", relevant=False, note="same value, unit kg/cm2(g) -> bar(g)")
    b.df.at[i, "Design_Pressure_Max_barg"] = f"{v:.3f}"
    S.append(b.save())

    # S12 full mixed revision
    b = Builder("S12", "Full mixed revision", rev01, info)
    for t in pick(conv & (info.MWP_bar > 5), 2, ["Delivered", "PO released"]):
        b.set_design_pressure(t, info.at[t, "MWP_bar"] * 1.2, "20 % above MWP"); b.expect(t, ["R1"])
    for t in pick(conv & (dp < info.MWP_bar * 0.6), 2, ["In manufacturing"]):
        b.set_design_pressure(t, dp[t] * 1.25, "+25 %, below MWP"); b.expect(t)
    for t in pick(conv & (dp <= info.URL_bar), 1, ["In manufacturing"]):
        b.set_range_max(t, info.at[t, "URL_bar"] * 1.1, "10 % above URL"); b.expect(t, ["R3"])
    for t in pick(seal & (info.Fill_Fluid == "Silicone 200") & (info.Has_Diaphragm_Seal == "Y") & info.Process_Connection.str.contains("Flanged"), 1, ["Delivered", "In manufacturing"]):
        b.set(t, "Design_Temp_Max_C", "220.0", note="above 205 C"); b.expect(t, ["R4"])
    for t in pick((info.Sour_Service == "N") & (info.NACE_Compliant == "N"), 1, ["Delivered", "In manufacturing"]):
        b.set(t, "Sour_Service", "Y", note="sour service added"); b.expect(t, ["R5"])
    for t in pick((info.SIL_Required == "0") & (info.SIL_Capability == 0), 1, ["PO released"]):
        b.set(t, "SIL_Required", "2", note="SIL 2 added"); b.expect(t, ["R9"])
    for t in pick(info.Gas_Group != "IIC", 1, ["In manufacturing"]):
        b.set(t, "Gas_Group", "IIC", note="gas group -> IIC"); b.expect(t)
    for t in pick(conv & (info.Accuracy == "±0.04%"), 1, ["In manufacturing"]):
        b.set(t, "Accuracy", "±0.025%", note="accuracy tightened (not covered by rules R1-R9)")
        b.expect(t)
        b.uncovered[t] = "accuracy +-0.025 % required, model +-0.035 % (no rule)"
    for t in pick(conv & (dp > 1), 1, ["PO released"]):
        b.set_design_pressure(t, dp[t] * 0.8, "design pressure reduced by 20 %"); b.expect(t)
    t = pick(conv, 1)[0]
    b.set(t, "Service", info.at[t, "Service"] + " ", relevant=False, note="trailing space (editorial)")
    for t in pick(conv & (info.SIL_Required == "0"), 1, ["Not ordered"]):
        b.delete(t)
    S.append(b.save())

    rows = []
    for g in S:
        rows.append({"Scenario": g["scenario"], "Title": g["title"], "Changes": len(g["changes"]),
                     "Relevant_Tags": len(g["relevant_changed_tags"]), "Editorial_Tags": len(g["editorial_only_tags"]),
                     "Expected_Fail": len(g["expected_fail"]), "Expected_Pass": len(g["expected_pass"]),
                     "Uncovered_Fail": len(g["uncovered_fail"]), "Deleted": len(g["deleted_tags"]), "Added": len(g["added_tags"]),
                     "Affected_Lines": len(g["affected_lines"]), "Committed_EUR": g["committed_eur"], "Exposure_EUR": g["exposure_eur"]})
    summ = pd.DataFrame(rows)
    summ.to_csv(os.path.join(config.SCEN, "ground_truth_summary.csv"), index=False)
    print(summ.to_string(index=False))


if __name__ == "__main__":
    main()
