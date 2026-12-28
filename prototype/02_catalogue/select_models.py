"""
Build the transmitter catalogue and assign a model configuration to every tag.

Inputs
    prototype/02_catalogue/catalogue_families.csv   range codes per vendor family, from public datasheets (with sources)
    prototype/02_catalogue/price_assumptions.csv     synthetic prices and lead times (assumptions, not vendor data)
    data/Instrument_Index_Rev01.csv                  anonymised engineering requirements (Rev 01)
Outputs (data/)
    Transmitter_Catalogue.xlsx / .csv                one row per orderable configuration that is used
    Instrument_Index_Rev01.xlsx / .csv               Selected_Model filled in, plus selection notes

Selection logic (what an instrument engineer does at Rev 01)
    A configuration = vendor family + range code + wetted material + options (NACE, SIL).
    For every tag, take the vendor family for its item group (conventional / diaphragm seal) and choose
    the smallest range code that satisfies all rules R1-R9 for the Rev 01 values; add the NACE and SIL
    options and the special wetted material only where Rev 01 requires them (cheapest suitable configuration).
"""
import csv
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, os.path.join(ROOT, "prototype", "01_import"))
from parse_datasheets import write_xlsx  # noqa: E402  (stdlib xlsx writer)

sys.path.insert(0, os.path.join(ROOT, "prototype"))
from sdt.rules import MATERIAL_EQUIV, check_rules  # noqa: E402  (rules R1-R9, shared with the twin)


def read_xlsx(path):
    """read the sheets written by write_xlsx (inline strings and numbers) -> [(name, table)]"""
    import re
    import zipfile
    from xml.sax.saxutils import unescape
    z = zipfile.ZipFile(path)
    names = re.findall(r'<sheet name="([^"]+)"', z.read("xl/workbook.xml").decode())
    sheets = []
    for i, n in enumerate(names, 1):
        rows = []
        for row in re.findall(r"<row [^>]*>(.*?)</row>", z.read(f"xl/worksheets/sheet{i}.xml").decode()):
            cells = {}
            for ref, body in re.findall(r'<c r="([A-Z]+)\d+"[^>]*>(.*?)</c>', row):
                m = re.search(r"<t[^>]*>(.*?)</t>", body) or re.search(r"<v>(.*?)</v>", body)
                col = 0
                for ch in ref:
                    col = col * 26 + ord(ch) - 64
                cells[col - 1] = unescape(m.group(1)) if m else ""
            rows.append([cells.get(j, "") for j in range(max(cells) + 1)] if cells else [])
        sheets.append((unescape(n), rows))
    return sheets


def read_csv(path):
    with open(path, encoding="utf-8") as f:
        return list(csv.DictReader(f))


# ------------------------------------------------------------------ configurations
def emerson_code(fam, nace, sil):
    """real Rosemount 3051S ordering code (3051S In-line ordering table):
    3051S + 2 (Classic) + T (in-line) + G (gage) + range 1A-4A + isolating diaphragm (2 = 316L, 3 = Alloy C-276)
    + process connection (E11 = 1/2-14 NPT female, B11 = assemble to one Rosemount 1199 seal) + A (4-20 mA HART)
    + 1A (Plantweb housing, aluminium, 1/2-14 NPT) + I1 (ATEX intrinsic safety) [+ QT (IEC 61508 safety certificate)]
    [+ Q15 (NACE MR0175/ISO 15156 certificate)]. The 1199 seal is a separate item; its material and fill fluid
    are appended as a descriptive suffix (not an Emerson order code)."""
    seal = fam["Family_Type"] == "seal"
    diaphragm = "2" if seal else fam["Material_Code"]
    code = f"3051S2TG{fam['Range_Code']}A{diaphragm}{'B11' if seal else 'E11'}A1AI1" + ("QT" if sil else "") + ("Q15" if nace else "")
    if seal:
        code += "+1199-" + ("316L" if fam["Material_Code"] == "CA" else "C276") + ("-SIL200" if fam["Fill_Code"] == "D" else "-SIL705")
    return code


def make_config(fam, nace, sil):
    opts = ("N" if nace else "") + ("S" if sil else "")
    if fam["Vendor_Code"] == "A":
        mid = emerson_code(fam, nace, sil)
    else:
        mid = f"{fam['Vendor_Code']}-{fam['Family_Code']}-{fam['Range_Code']}-{fam['Material_Code']}" + (f"-{opts}" if opts else "")
    c = dict(fam)
    for k in ("LRL_bar", "URL_bar", "MWP_bar", "OPL_bar", "Temp_Min_C", "Temp_Max_C"):
        c[k] = float(fam[k])
    c.update({"Model_ID": mid, "Manufacturer": fam["Vendor"], "Family": fam["Family_Code"],
              "NACE_Compliant": "Y" if nace else "N", "Ex_Zone_Min": int(fam["Ex_Zone_Min"]),
              "SIL_Capability": int(fam["SIL_Capability"]) if sil else 0})
    return c


def candidates(fams, family_type, vendor_code, need_material, nace, sil, prices):
    out = []
    for f in fams:
        if f["Family_Type"] != family_type or f["Vendor_Code"] != vendor_code:
            continue
        if need_material not in f["Satisfies"].split(";"):
            continue
        if nace and f["NACE_Available"] != "Y":
            continue
        if sil and int(f["SIL_Capability"]) < 2:
            continue
        c = make_config(f, nace, sil)
        c["Unit_Price_EUR"], c["Lead_Time_Weeks"] = price(c, prices)
        out.append(c)
    return sorted(out, key=lambda c: (c["URL_bar"], c["Unit_Price_EUR"]))


def price(cfg, prices):
    p = prices[(cfg["Manufacturer"], cfg["Family_Type"])]
    total = float(p["Base_EUR"]) + float(p["Per_Range_Step_EUR"]) * int(cfg["Range_Step"])
    if "C276" in cfg["Satisfies"].split(";"):
        total += float(p["C276_Adder_EUR"])
    if cfg["NACE_Compliant"] == "Y":
        total += float(p["NACE_Adder_EUR"])
    if cfg["Fill_Code"] == "R":
        total += float(p["High_Temp_Fill_Adder_EUR"])
    if cfg["SIL_Capability"]:
        total += float(p["SIL_Adder_EUR"])
    return round(total, -1), int(p["Lead_Time_Weeks"])


def main():
    fams = read_csv(os.path.join(HERE, "catalogue_families.csv"))
    prices = {(p["Vendor"], p["Family_Type"]): p for p in read_csv(os.path.join(HERE, "price_assumptions.csv"))}
    award = {p["Family_Type"]: p["Vendor_Code"] for p in read_csv(os.path.join(HERE, "price_assumptions.csv")) if p["Awarded"] == "Y"}
    tags = read_csv(os.path.join(ROOT, "data", "Instrument_Index_Rev01.csv"))

    used, notes = {}, []
    for t in tags:
        ftype = "seal" if t["Has_Diaphragm_Seal"] == "Y" else "conventional"
        material = MATERIAL_EQUIV.get(t["Wetted_Material"], t["Wetted_Material"])
        nace, sil = t["Sour_Service"] == "Y", int(t["SIL_Required"] or 0) > 0
        best, best_fail = None, None
        for cfg in candidates(fams, ftype, award[ftype], material, nace, sil, prices):
            failed = [k for k, (ok, _) in check_rules(t, cfg).items() if ok is False]
            if best is None or len(failed) < len(best_fail):
                best, best_fail = cfg, failed
            if not failed:
                break
        if best is None:
            t["Selected_Model"], t["Selection_Note"] = "", "NO CANDIDATE"
        else:
            used[best["Model_ID"]] = best
            t["Selected_Model"] = best["Model_ID"]
            r = check_rules(t, best)
            missing = [k for k, (ok, _) in r.items() if ok is None]
            if best_fail:
                t["Selection_Note"] = "REVIEW: " + "; ".join(f"{k} fails ({r[k][1]})" for k in best_fail)
            elif missing:
                t["Selection_Note"] = "not checkable: " + ", ".join(sorted({r[k][1] for k in missing}))
            else:
                t["Selection_Note"] = "all applicable rules R1-R9 pass"
        notes.append(t)

    cat_cols = ["Model_ID", "Manufacturer", "Family", "Product_Family_Public", "Family_Type", "Range_Code", "LRL_bar", "URL_bar", "MWP_bar", "OPL_bar",
                "Temp_Min_C", "Temp_Max_C", "Material_Code", "Wetted_Material", "Satisfies", "Fill_Fluid", "NACE_Compliant", "Process_Connection", "Ex_Protection", "Ex_Zone_Min",
                "Gas_Group", "Temp_Class", "SIL_Capability", "Accuracy", "Unit_Price_EUR", "Lead_Time_Weeks", "Source"]
    cat = [cat_cols] + [[c[k] for k in cat_cols] for c in sorted(used.values(), key=lambda c: c["Model_ID"])]
    fam_cols = list(fams[0].keys())
    fam_table = [fam_cols] + [[f[k] for k in fam_cols] for f in fams]
    price_rows = read_csv(os.path.join(HERE, "price_assumptions.csv"))
    price_table = [list(price_rows[0].keys())] + [list(p.values()) for p in price_rows]
    write_xlsx(os.path.join(ROOT, "data", "Transmitter_Catalogue.xlsx"),
               [("Catalogue", cat), ("Range_Codes_All", fam_table), ("Price_Assumptions", price_table)])
    with open(os.path.join(ROOT, "data", "Transmitter_Catalogue.csv"), "w", newline="", encoding="utf-8") as f:
        csv.writer(f).writerows(cat)

    idx_cols = list(tags[0].keys())
    if "Selection_Note" not in idx_cols:
        idx_cols.insert(idx_cols.index("Selected_Model") + 1, "Selection_Note")
    with open(os.path.join(ROOT, "data", "Instrument_Index_Rev01.csv"), "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=idx_cols)
        w.writeheader()
        w.writerows(notes)
    xlsx = os.path.join(ROOT, "data", "Instrument_Index_Rev01.xlsx")
    other = [(n, t) for n, t in read_xlsx(xlsx) if n != "Instrument_Index"]
    for n, t in other:
        if n == "Data_Dictionary" and not any(r and r[0] == "Selection_Note" for r in t):
            t.append(["Selection_Note", "Result of the model selection: rules passed or REVIEW (rule fails)", ""])
    write_xlsx(xlsx, [("Instrument_Index", [idx_cols] + [[n.get(c, "") for c in idx_cols] for n in notes])] + other)

    # summary
    from collections import Counter
    print("tags:", len(notes), "| configurations used:", len(used))
    print("notes:", Counter(n["Selection_Note"].split(":")[0] for n in notes))
    for n in notes:
        if n["Selection_Note"].startswith("REVIEW"):
            print(" ", n["Tag_No"], n["Selected_Model"], n["Selection_Note"])
    print("per model:", Counter(n["Selected_Model"] for n in notes).most_common())
    unsuitable = [(n["Tag_No"], n["Selection_Note"]) for n in notes if not n["Selected_Model"]]
    if unsuitable:
        print("UNSUITABLE:", unsuitable)


if __name__ == "__main__":
    main()
