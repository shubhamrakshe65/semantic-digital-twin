"""
Document-based baseline (current practice), simulated as a written procedure.

Step 1  spreadsheet comparison: Rev 01 and Rev 02 are compared cell by cell (all columns except the
        revision number and date); every row with a difference, and every added or deleted row, is flagged.
Step 2  manual tracing: for every flagged tag the engineer looks the tag up in the tag/BOM list, then the
        BOM line in the BOM/PO file, then the status of that PO line in the status report.
There is no link between the files and no suitability check, so every flagged tag is traced.

Counting rule: one manual step = one look-up of one record in one document.
"""
import pandas as pd

LOOKUPS_STEP1 = 1   # review the flagged row in the comparison sheet
LOOKUPS_STEP2 = 3   # tag/BOM list, BOM/PO file, status report


def run(rev01, rev02, bom, tag_bom):
    skip = {"Revision", "Revision_Date"}
    a, b = rev01.set_index("Tag_No"), rev02.set_index("Tag_No")
    cols = [c for c in a.columns if c not in skip]
    flagged = {}
    for t in sorted(set(a.index) - set(b.index)):
        flagged[t] = "deleted row"
    for t in sorted(set(b.index) - set(a.index)):
        flagged[t] = "added row"
    for t in sorted(set(a.index) & set(b.index)):
        d = [c for c in cols if str(a.at[t, c]) != str(b.at[t, c])]
        if d:
            flagged[t] = ", ".join(d)
    t2b = dict(zip(tag_bom.Tag_No, tag_bom.BOM_Line))
    bomd = bom.set_index("BOM_Line")
    steps = len(flagged) * LOOKUPS_STEP1
    traced = []
    for t in flagged:
        if t in t2b:
            steps += LOOKUPS_STEP2
            ln = bomd.loc[t2b[t]]
            traced.append({"Tag_No": t, "BOM_Line": t2b[t], "PO_No": ln.PO_No, "Status": ln.Status,
                           "Unit_Price_EUR": float(ln.Unit_Price_EUR)})
        else:
            steps += 1          # looked up in the tag/BOM list, not found
            traced.append({"Tag_No": t, "BOM_Line": "", "PO_No": "", "Status": "not in BOM", "Unit_Price_EUR": 0.0})
    traced = pd.DataFrame(traced, columns=["Tag_No", "BOM_Line", "PO_No", "Status", "Unit_Price_EUR"])
    return {"flagged": flagged, "traced": traced, "lines": sorted(set(traced.BOM_Line) - {""}),
            "manual_steps": steps, "value_under_review_eur": float(traced.Unit_Price_EUR.sum())}
