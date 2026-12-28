"""
Write the two revisions as complete Excel workbooks (no open fields) and the cost sheet.

data/Datasheets_Rev01_Complete.xlsx
    Rev01            complete Rev 01 of the 151 tags, including the purchase fields that are open in the source
    Open_Values_Log  every value that was filled (rules F1-F8) with its basis
    Cost_Sheet       BOM/PO lines with model, quantity, unit price, line value and status
    Price_Basis      price assumptions per vendor family
data/Datasheets_Rev02_Scenarios.xlsx
    Changes          all changes of the twelve scenarios
    S01 ... S12      complete Rev 02 of each scenario
Purchase fields: Manufacturer and Model_No follow from the model selection, the instrument range from the
range code of the selected model; weight, material code and manifold packing are synthetic assumptions (F6-F8).
"""
import json
import os
import sys

import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "01_import"))
sys.path.insert(0, os.path.join(HERE, ".."))
from parse_datasheets import write_xlsx  # noqa: E402
from sdt import config  # noqa: E402

WEIGHT_KG = {"conventional": 3.0, "seal": 6.0}   # synthetic assumption (F7)
PACKING = "PTFE"                                  # synthetic assumption (F8)


def table(df):
    rows = df.where(df.notna(), "").values.tolist()
    return [list(df.columns)] + [["" if str(v) == "nan" else str(v) for v in r] for r in rows]


def purchase_fields(df, cat):
    df = df.copy()
    m = df.Selected_Model.map
    codes = {mid: f"MAT-PT-{i:03d}" for i, mid in enumerate(sorted(cat.index), 1)}
    df["Manufacturer"] = m(cat.Manufacturer).fillna("")
    df["Model_No"] = df.Selected_Model
    df["Instrument_Range_Min_bar"] = m(cat.LRL_bar)
    df["Instrument_Range_Max_bar"] = m(cat.URL_bar)
    df["Weight_kg"] = m(cat.Family_Type).map(WEIGHT_KG)
    df["Material_Code"] = m(codes).fillna("")
    df["Manifold_Packing"] = df.Manifold.apply(lambda v: PACKING if v else "")
    return df


def main():
    cat = pd.read_csv(config.CATALOGUE).set_index("Model_ID")
    rev01 = purchase_fields(pd.read_csv(config.INDEX_REV01, dtype=str).fillna(""), cat)
    log = pd.read_csv(os.path.join(config.DATA, "Open_Values_Log.csv"), dtype=str).fillna("")
    extra = []
    for _, r in rev01.iterrows():
        extra += [
            {"Tag_No": r.Tag_No, "Field": "Manufacturer / Model_No", "Source_Entry": "(open)", "Filled_Value": r.Model_No,
             "Rule": "F5", "Basis": "model selection (smallest suitable Rosemount 3051S configuration)"},
            {"Tag_No": r.Tag_No, "Field": "Instrument_Range_Max_bar", "Source_Entry": "(open)", "Filled_Value": r.Instrument_Range_Max_bar,
             "Rule": "F6", "Basis": "upper range limit of the selected range code"},
            {"Tag_No": r.Tag_No, "Field": "Weight_kg / Material_Code", "Source_Entry": "(open)", "Filled_Value": f"{r.Weight_kg} / {r.Material_Code}",
             "Rule": "F7", "Basis": "synthetic assumption"}]
        if r.Manifold_Packing:
            extra.append({"Tag_No": r.Tag_No, "Field": "Manifold_Packing", "Source_Entry": "(open)", "Filled_Value": PACKING,
                          "Rule": "F8", "Basis": "synthetic assumption"})
    log = pd.concat([log, pd.DataFrame(extra)], ignore_index=True)
    bom = pd.read_csv(config.BOM_CSV, dtype={"PO_No": str}).fillna("")
    prices = pd.read_csv(os.path.join(config.ROOT, "prototype", "02_catalogue", "price_assumptions.csv"))
    write_xlsx(os.path.join(config.DATA, "Datasheets_Rev01_Complete.xlsx"),
               [("Rev01", table(rev01)), ("Open_Values_Log", table(log)), ("Cost_Sheet", table(bom)), ("Price_Basis", table(prices))])

    sheets, changes = [], []
    for i in range(1, 13):
        sid = f"S{i:02d}"
        d = os.path.join(config.SCEN, sid)
        rev02 = purchase_fields(pd.read_csv(os.path.join(d, "Instrument_Index_Rev02.csv"), dtype=str).fillna(""), cat)
        sheets.append((sid, table(rev02)))
        gt = json.load(open(os.path.join(d, "ground_truth.json"), encoding="utf-8"))
        changes += [{"Scenario": sid, "Title": gt["title"], **c} for c in gt["changes"]]
    write_xlsx(os.path.join(config.DATA, "Datasheets_Rev02_Scenarios.xlsx"), [("Changes", table(pd.DataFrame(changes)))] + sheets)
    print("log rows:", log.groupby("Rule").size().to_dict(), "| bom lines:", len(bom))


if __name__ == "__main__":
    main()
