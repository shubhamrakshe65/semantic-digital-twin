"""
Generate the synthetic procurement data (BOM, purchase orders, status) for Rev 01.

All tags are on one requisition and awarded to one vendor. The requisition is split into four
purchase orders by plant section (tag number area), as is usual when deliveries are phased:
    PO-01  areas 04-19  (thermal stage / reaction furnace, Claus section)
    PO-02  areas 20-39  (tail-gas treatment)
    PO-03  areas 40-59  (incinerator, sulphur handling)
    PO-04  areas 80-99  (utilities / offsites)
One BOM line = one model configuration within one PO package; lines with status 'Not ordered'
are still in the requisition and have no PO number yet; quantity = number of tags with that model.
Each BOM line has one procurement status, drawn with a fixed seed from the status mix below.

Outputs (data/): Procurement_BOM_PO.xlsx (sheets BOM_PO_Lines, Tag_BOM, Purchase_Orders, Parameters),
                 Procurement_BOM.csv, Procurement_Tag_BOM.csv
"""
import os
import random
import sys

import pandas as pd

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
from sdt import config  # noqa: E402

PO_SECTIONS = [("PO-01", 0, 19, "Thermal / Claus section"), ("PO-02", 20, 39, "Tail-gas treatment"),
               ("PO-03", 40, 59, "Incinerator / sulphur handling"), ("PO-04", 60, 99, "Utilities / offsites")]
# status mix per PO (the earlier the section, the further procurement has progressed) - assumption
STATUS_MIX = {
    "PO-01": {"Not ordered": 0.00, "PO released": 0.20, "In manufacturing": 0.50, "Delivered": 0.30},
    "PO-02": {"Not ordered": 0.00, "PO released": 0.40, "In manufacturing": 0.45, "Delivered": 0.15},
    "PO-03": {"Not ordered": 0.10, "PO released": 0.60, "In manufacturing": 0.30, "Delivered": 0.00},
    "PO-04": {"Not ordered": 0.50, "PO released": 0.50, "In manufacturing": 0.00, "Delivered": 0.00},
}
PO_DATES = {"PO-01": "2023-06-15", "PO-02": "2023-07-20", "PO-03": "2023-09-05", "PO-04": "2023-11-10"}


def area(tag):
    return int(tag.split("-")[1][:2])


def po_of(tag):
    a = area(tag)
    return next(p for p, lo, hi, _ in PO_SECTIONS if lo <= a <= hi)


def main():
    rng = random.Random(config.SEED)
    idx = pd.read_csv(config.INDEX_REV01, dtype=str).fillna("")
    cat = pd.read_csv(config.CATALOGUE, dtype=str).set_index("Model_ID")
    idx["PO_No"] = idx.Tag_No.map(po_of)

    lines, tag_bom = [], []
    n = 0
    for (po, model), grp in idx.groupby(["PO_No", "Selected_Model"], sort=True):
        n += 1
        bom = f"BOM-{n:03d}"
        mix = STATUS_MIX[po]
        status = rng.choices(list(mix), weights=list(mix.values()))[0]
        price = float(cat.loc[model, "Unit_Price_EUR"])
        ordered = status != "Not ordered"
        k = len([l for l in lines if l["Package"] == po and l["PO_No"]]) + 1
        lines.append({"BOM_Line": bom, "Package": po, "PO_No": po if ordered else "",
                      "PO_Line": f"{po}/{k * 10:03d}" if ordered else "",
                      "Model_ID": model, "Quantity": len(grp), "Unit_Price_EUR": price,
                      "Line_Value_EUR": price * len(grp), "Status": status,
                      "Lead_Time_Weeks": int(cat.loc[model, "Lead_Time_Weeks"])})
        tag_bom += [{"Tag_No": t, "BOM_Line": bom} for t in grp.Tag_No]
    lines = pd.DataFrame(lines)
    tag_bom = pd.DataFrame(tag_bom).sort_values("Tag_No")
    pos = pd.DataFrame([{"PO_No": p, "Section": s, "Vendor": "Emerson", "PO_Date": PO_DATES[p],
                         "Lines": int((lines.PO_No == p).sum()),
                         "Lines_Not_Ordered": int(((lines.Package == p) & (lines.PO_No == "")).sum()), "Value_EUR": float(lines.loc[lines.PO_No == p, "Line_Value_EUR"].sum())}
                        for p, _, _, s in PO_SECTIONS])
    params = pd.DataFrame([{"Parameter": "Random seed", "Value": config.SEED},
                           {"Parameter": "Status factors", "Value": str(config.STATUS_FACTORS)},
                           {"Parameter": "Status mix per PO", "Value": str(STATUS_MIX)},
                           {"Parameter": "Basis", "Value": "SYNTHETIC data for the thesis; prices from Transmitter_Catalogue (assumptions)"}])
    with pd.ExcelWriter(config.PROC_XLSX) as xw:
        lines.to_excel(xw, sheet_name="BOM_PO_Lines", index=False)
        tag_bom.to_excel(xw, sheet_name="Tag_BOM", index=False)
        pos.to_excel(xw, sheet_name="Purchase_Orders", index=False)
        params.to_excel(xw, sheet_name="Parameters", index=False)
    lines.to_csv(config.BOM_CSV, index=False)
    tag_bom.to_csv(config.TAG_BOM_CSV, index=False)

    print(f"BOM/PO lines: {len(lines)} | tags: {len(tag_bom)} | total value EUR {lines.Line_Value_EUR.sum():,.0f}")
    print(lines.groupby("Status").agg(lines=("BOM_Line", "count"), units=("Quantity", "sum"), value=("Line_Value_EUR", "sum")))
    print(pos.to_string(index=False))


if __name__ == "__main__":
    main()
