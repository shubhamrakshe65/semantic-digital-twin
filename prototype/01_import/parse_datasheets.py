"""
Parse the pressure-transmitter datasheet set (one datasheet per tag) into an
anonymised instrument index.

Usage
    swift extract_pdf_text.swift <datasheets.pdf> <text.txt>      # macOS PDFKit
    python3 parse_datasheets.py <text.txt> <output_folder> [private_folder]

Output (output_folder)
    Instrument_Index_Rev01_parsed.xlsx / .csv  sheets: Instrument_Index, Data_Dictionary, Validation
    (values still open in the source are flagged; fill_open_values.py completes them)
Output (private_folder, CONFIDENTIAL - never part of the thesis)
    Tag_Mapping_CONFIDENTIAL.csv  original tag -> anonymised tag

Anonymisation
    - unit prefix removed from tags and equipment numbers (NNNN-PT-0401 -> PT-0401)
    - P&ID numbers shortened to the sheet number (PID-050)
    - line numbers reduced to size-fluid code-sequence; piping class dropped
    - project, owner, contractor, document and requisition numbers not exported
    - certification authority names not exported (only zone, gas group, T-class)
Units
    - all pressures converted to bar(g); the original value and unit are kept
"""
import csv
import os
import re
import sys
import zipfile
from xml.sax.saxutils import escape

# ---------------------------------------------------------------- units
TO_BAR = {
    "kg/cm2-g": 0.980665, "kg/cm2g": 0.980665, "kg/cm2": 0.980665,
    "bar": 1.0, "barg": 1.0, "bar(g)": 1.0, "bar-g": 1.0,
    "mbar": 0.001, "kpa": 0.01, "mpa": 10.0,
    "mmwc": 9.80665e-5, "mm wc": 9.80665e-5, "mmh2o": 9.80665e-5,
    "psi": 0.0689476, "psig": 0.0689476,
}
UNIT_RE = r"(kg/cm2-g|kg/cm2g|kg/cm2|bar\(g\)|bar-g|barg|mbar|bar|kpa|mpa|mm\s?wc|mmh2o|psig|psi)"


def num_tokens(segment):
    """numbers in a value block; 'ATM' counts as 0 (gauge)"""
    seg = re.sub(r"\bATM\b", "0", segment, flags=re.I)
    return [float(x) for x in re.findall(r"(?<![\w.])-?\d+(?:\.\d+)?(?![\w\"])", seg)]


def between(page, start, end):
    i = page.find(start)
    if i < 0:
        return ""
    i += len(start)
    j = page.find(end, i) if end else -1
    return page[i:j] if j >= 0 else page[i:]


def lines(segment):
    return [l.strip() for l in segment.split("\n") if l.strip()]


def value_block(page, label, next_label):
    """numeric block (min/nor/max) with its unit"""
    seg = between(page, label, next_label)
    seg = re.sub(r"\n\s*\d{1,2}\s*$", "", seg.rstrip())          # drop the next row number
    seg = re.sub(r"\b(Min\.|Nor|Max\.|Unit)\b", " ", seg)
    unit = re.search(UNIT_RE, seg, re.I)
    unit_txt = unit.group(1).lower().replace(" ", "") if unit else ""
    seg_wo_unit = re.sub(UNIT_RE, " ", seg, flags=re.I)
    nums = num_tokens(seg_wo_unit)
    open_mark = bool(re.search(r"hold", seg, re.I))   # value marked as still open in the source
    vta = bool(re.search(r"\bVTA\b", seg))
    return nums, unit_txt, open_mark, vta


def to_bar(v, unit):
    if v is None or unit not in TO_BAR:
        return None
    return round(v * TO_BAR[unit], 4)


# ---------------------------------------------------------------- anonymisation
def anon_tag(t):
    return re.sub(r"^\d{4}-", "", t)


def anon_text(s):
    s = re.sub(r"\b\d{4}-([A-Z]{1,4}-\d)", r"\1", s)          # NNNN-V-004 -> V-004
    return re.sub(r"\s+", " ", s).strip()


def anon_pid(s):
    m = re.search(r"PID-(\w+)", s)
    return f"PID-{m.group(1)}" if m else ""


def anon_line(s):
    # 8"-FG-NNNN-0402-<class>-<insulation> -> 8"-FG-0402
    m = re.match(r'\s*([\dX/ ]+")-([A-Z]+)-\d{4}-(\d+|X+)', s)
    return f'{m.group(1)}-{m.group(2)}-{m.group(3)}' if m else ("" if re.match(r"\s*N/?A", s, re.I) else "check")


def clean(v):
    v = (v or "").strip()
    return "" if v.upper() in ("N/A", "NA", "-") else v


# ---------------------------------------------------------------- parse one datasheet
def parse_page(p):
    r = {}
    r["Tag_Original"] = lines(between(p, "Tag Number", "\n2\n"))[0]
    r["Tag_No"] = anon_tag(r["Tag_Original"])
    r["Instrument_Type"] = r["Tag_No"].split("-")[0]
    r["Service"] = anon_text(" ".join(lines(between(p, "Service", "\n3\n"))))
    pid_nace = lines(between(p, "Nace Applicable", "Instr. PED"))
    r["PID_No"] = anon_pid(pid_nace[0]) if pid_nace else ""
    nace = pid_nace[1] if len(pid_nace) > 1 else ""
    r["Sour_Service"] = "Y" if nace.lower().startswith("y") else "N"
    sil = lines(between(p, "SIL Certification", "\n6\n"))
    m = re.search(r"SIL\s*(\d)", sil[0] if sil else "")
    r["SIL_Required"] = int(m.group(1)) if m else 0
    vl = lines(between(p, "Line Number", "\n7\n"))
    r["Vessel_No"] = anon_text(clean(vl[0])) if vl else ""
    r["Process_Line"] = anon_line(vl[1]) if len(vl) > 1 else ""
    ls = lines(between(p, "Piping Class", "\n8\n"))
    r["Line_Size"] = clean(ls[0]) if ls else ""
    lm = lines(between(p, "Line Schedule", "Operating Conditions"))
    r["Line_Material"] = clean(lm[0]).replace("Carbon Steel", "Carbon steel") if lm else ""
    fl = lines(between(p, "Special Conditions", "\n10\n"))
    r["Fluid"] = clean(fl[0]) if fl else ""
    r["Special_Conditions"] = clean(fl[1]) if len(fl) > 1 else ""
    st = between(p, "State -", "\n11\n")
    r["Fluid_State"] = clean(" ".join(lines(st)))

    nums, unit, _, vta = value_block(p, "Operating Pressure (Min / Nor / Max)", "\n12\n")
    r["Operating_Pressure_Orig"] = " / ".join(f"{n:g}" for n in nums)
    r["Operating_Pressure_Unit_Orig"] = unit
    r["Operating_Pressure_Max_barg"] = to_bar(max(nums), unit) if nums else None

    nums_t, _, _, _ = value_block(p, "Operat. Temperature (Min / Nor / Max)", "\n13\n")
    r["Operating_Temp_Max_C"] = max(nums_t) if nums_t else None

    nums, unit, open_mark, vta = value_block(p, "Design Press. :", "\n14\n")
    r["Design_Pressure_Orig"] = " / ".join(f"{n:g}" for n in nums)
    r["Design_Pressure_Unit_Orig"] = unit
    r["Design_Open"] = "Y" if open_mark else "N"
    r["Design_Pressure_Max_barg"] = to_bar(max(nums), unit) if nums and not open_mark else None
    r["Design_Pressure_Min_barg"] = to_bar(min(nums), unit) if len(nums) > 1 else None

    nums_t, _, open_t, _ = value_block(p, "Design Temp. :", "Pressure Transmitter")
    r["Design_Temp_Max_C"] = max(nums_t) if nums_t and not open_t else None
    if open_t:
        r["Design_Open"] = "Y"

    nums, unit, open_mark, vta = value_block(p, "Calibrat. Range :", "System Range")
    r["Range_Orig"] = " / ".join(f"{n:g}" for n in nums)
    r["Range_Unit_Orig"] = unit
    r["Range_Min_barg"] = to_bar(nums[0], unit) if nums else None
    r["Range_Max_barg"] = to_bar(nums[-1], unit) if nums else None
    r["Range_Open"] = "Y" if open_mark else "N"

    acc = re.search(r"Accuracy Power Supply\s*(\S+)", p)
    r["Accuracy"] = acc.group(1) if acc else ""
    out = re.search(r"Output Signal\s*(.+)", p)
    r["Output_Signal"] = out.group(1).strip() if out else ""
    el = re.search(r"Element Type Element Material\s*(\S+)\s+(.+)", p)
    r["Element_Type"] = el.group(1) if el else ""
    r["Element_Material"] = el.group(2).strip() if el else ""
    wm = re.search(r"Wetted Part Material O-Rings Material\s*(.+)", p)
    wm_parts = wm.group(1).strip().rsplit(" ", 1) if wm else ["", ""]
    r["Wetted_Material"] = wm_parts[0]
    r["O_Ring_Material"] = wm_parts[1] if len(wm_parts) > 1 else ""
    bf = re.search(r"Bolts Material Fill Fluid\s*(\S+)\s+(.+)", p)
    r["Bolts_Material"] = bf.group(1) if bf else ""
    r["Fill_Fluid"] = bf.group(2).strip() if bf else ""
    ho = re.search(r"Housing Material\s*(.+)", p)
    r["Housing_Material"] = ho.group(1).strip() if ho else ""
    pc = re.search(r"Electrical Connection Process Connection\s*(.+)", p)
    pc_txt = pc.group(1).strip() if pc else ""
    m = re.match(r'(1/2" NPT\(F\))\s+(.+)', pc_txt)
    r["Electrical_Connection"] = m.group(1) if m else ""
    r["Process_Connection"] = m.group(2).strip() if m else pc_txt

    ar = re.search(r"Area Classification Req\. Safety\s*(.+)", p)
    ar_txt = ar.group(1) if ar else ""
    z = re.search(r"Zone\s*(\d)", ar_txt)
    g = re.search(r"Gr\.\s*(.+?)\s+(T\d)", ar_txt)
    r["Hazardous_Area_Zone"] = int(z.group(1)) if z else None
    r["Gas_Group"] = g.group(1).replace(" ", "") if g else ""
    r["Temp_Class"] = g.group(2) if g else ""
    pr = re.search(r"Elec Protection Class Enclosure Protection\s*(\S+)\s+(.+)", p)
    r["Ex_Protection"] = re.sub(r"^Ex'?(\w+)'?$", r"Ex \1", pr.group(1)) if pr else ""
    r["Enclosure"] = pr.group(2).replace("Min.", "").strip() if pr else ""

    # diaphragm seal
    sz = between(p, "Size Rating Face", "Seal Type")
    sz = re.sub(r"Flanged|N/A", " ", sz)
    sz = re.sub(r"\n\s*\d{1,2}\s*(?=\n|$)", " ", sz)                 # row numbers
    r["Seal_Size_Rating_Face"] = re.sub(r"\s+", " ", sz).strip()
    dm = re.search(r"Diaphragm Material\s*(.+)", p)
    r["Diaphragm_Material"] = clean(dm.group(1)) if dm else ""
    r["Has_Diaphragm_Seal"] = "Y" if r["Diaphragm_Material"] else "N"
    cl = re.search(r"Capillary Material Capillary Length\s*(.+)", p)
    cl_txt = clean(cl.group(1)) if cl else ""
    cl_len = re.search(r"(\d+(?:\.\d+)?)\s*m\b", cl_txt)
    r["Capillary_Length_m"] = float(cl_len.group(1)) if cl_len else None

    mf = between(p, "Type Size Rating", "Body Material")
    mf_l = lines(mf)
    r["Manifold"] = clean(mf_l[0].split("  ")[0]) if mf_l else ""
    r["Manifold"] = re.sub(r"\s*(1/2\"|N/A|NA).*$", "", r["Manifold"]).strip()

    rev = re.search(r"Rev\s*:\s*(\d+)", p)
    r["Revision"] = f"{int(rev.group(1)):02d}" if rev else ""
    r["Revision_Date"] = "2023-03-18" if r["Revision"] == "01" else ""
    r["Selected_Model"] = ""            # TBA in the source: assigned later from the catalogue
    return r


COLUMNS = [
    ("Tag_No", "Anonymised tag number (unit prefix removed)", "PT-0401"),
    ("Instrument_Type", "PT = pressure transmitter, PZT = pressure transmitter for safety function", "PT"),
    ("Revision", "Datasheet revision", "01"),
    ("Revision_Date", "Issue date of the revision", "2023-03-18"),
    ("Service", "Service description (equipment numbers anonymised)", "FUEL GAS (FROM V-004)"),
    ("PID_No", "P&ID sheet (anonymised)", "PID-050"),
    ("Vessel_No", "Equipment the instrument is mounted on, if any", "T-001"),
    ("Process_Line", "Line: size-fluid code-sequence (anonymised)", '8"-FG-0402'),
    ("Line_Size", "Nominal line size", '8"'),
    ("Line_Material", "Line material", "Carbon steel"),
    ("Fluid", "Process fluid", "Fuel Gas"),
    ("Fluid_State", "Gas / Vapour or Liquid", "Gas / Vapor"),
    ("Special_Conditions", "Special process conditions", ""),
    ("Sour_Service", "NACE MR0175 applicable (Y/N) - rule R5", "N"),
    ("Operating_Pressure_Max_barg", "Highest operating pressure, bar(g)", 3.24),
    ("Operating_Temp_Max_C", "Highest operating temperature, deg C", 60),
    ("Design_Pressure_Max_barg", "Design pressure, bar(g) - rules R1, R2", 6.86),
    ("Design_Pressure_Min_barg", "Lower design pressure, bar(g), if given", 0),
    ("Design_Temp_Max_C", "Design temperature, deg C - rule R4", 70),
    ("Range_Min_barg", "Calibration range minimum, bar(g) - rule R3", 0),
    ("Range_Max_barg", "Calibration range maximum, bar(g) - rule R3", 5.88),
    ("Range_Open", "Calibration range still open in the source (Y/N)", "N"),
    ("Design_Open", "Design pressure or temperature still open in the source (Y/N)", "N"),
    ("Accuracy", "Required accuracy", "+/-0.04%"),
    ("Output_Signal", "Output signal", "4-20 mA DC"),
    ("Element_Type", "Sensing element type", "Diaphragm"),
    ("Element_Material", "Sensing element material", "SS316"),
    ("Wetted_Material", "Wetted parts material - rule R6", "SS316"),
    ("O_Ring_Material", "O-ring material", "Teflon"),
    ("Fill_Fluid", "Fill fluid", "Silicon Oil"),
    ("Housing_Material", "Housing material", "Epoxy coated die cast aluminium"),
    ("Process_Connection", "Required process connection - rule R7", '1/2" NPT(F)'),
    ("Electrical_Connection", "Electrical connection", '1/2" NPT(F)'),
    ("Hazardous_Area_Zone", "Hazardous area zone - rule R8", 1),
    ("Gas_Group", "Gas group - rule R8", "IIA&IIB"),
    ("Temp_Class", "Temperature class - rule R8", "T3"),
    ("Ex_Protection", "Required type of protection", "Ex ia"),
    ("Enclosure", "Minimum enclosure protection", "IP65"),
    ("SIL_Required", "Required SIL (0 = none) - rule R9", 2),
    ("Has_Diaphragm_Seal", "Remote diaphragm seal (Y/N)", "N"),
    ("Seal_Size_Rating_Face", "Seal flange size, rating, face", '1 1/2" 300# RF'),
    ("Diaphragm_Material", "Seal diaphragm material", "SS316"),
    ("Capillary_Length_m", "Capillary length, m", 3),
    ("Manifold", "Manifold type", "2-Valve Manifold"),
    ("Selected_Model", "Selected transmitter model (empty: not yet selected in the source)", ""),
    ("Design_Pressure_Orig", "Design pressure values as in the source (traceability)", "0 / 7"),
    ("Design_Pressure_Unit_Orig", "Unit in the source", "kg/cm2-g"),
    ("Range_Orig", "Calibration range values as in the source", "0 / 6"),
    ("Range_Unit_Orig", "Unit in the source", "kg/cm2-g"),
    ("Operating_Pressure_Orig", "Operating pressure values as in the source", "3.3"),
    ("Operating_Pressure_Unit_Orig", "Unit in the source", "kg/cm2-g"),
]


# ---------------------------------------------------------------- validation
def _ident_re():
    """identifiers that must not appear after anonymisation (kept in the confidential folder, not in the code)"""
    p = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "data", "private_CONFIDENTIAL", "identifiers.txt")
    if not os.path.exists(p):
        return None
    with open(p, encoding="utf-8") as f:
        words = [w.strip() for w in f if w.strip()]
    return re.compile(r"\b(" + "|".join(map(re.escape, words)) + r")\b") if words else None


IDENT_RE = _ident_re()


def validate(rows):
    checks = []
    tags = [r["Tag_No"] for r in rows]
    dup = sorted({t for t in tags if tags.count(t) > 1})
    checks.append(("Datasheets parsed", len(rows), ""))
    checks.append(("Duplicate tags", len(dup), ", ".join(dup)))
    for col in ["Design_Pressure_Max_barg", "Design_Temp_Max_C", "Range_Max_barg", "Process_Connection",
                "Wetted_Material", "Hazardous_Area_Zone", "Gas_Group", "PID_No", "Fluid"]:
        miss = [r["Tag_No"] for r in rows if r[col] in (None, "")]
        checks.append((f"Missing {col}", len(miss), ", ".join(miss[:15]) + (" ..." if len(miss) > 15 else "")))
    for col in ["Design_Pressure_Unit_Orig", "Range_Unit_Orig"]:
        units = {}
        for r in rows:
            units[r[col] or "(none)"] = units.get(r[col] or "(none)", 0) + 1
        checks.append((f"Units in {col}", len(units), "; ".join(f"{k}: {v}" for k, v in sorted(units.items()))))
    inv = [r["Tag_No"] for r in rows if r["Range_Min_barg"] is not None and r["Range_Max_barg"] is not None
           and r["Range_Min_barg"] > r["Range_Max_barg"]]
    checks.append(("Invalid range (min > max)", len(inv), ", ".join(inv)))
    open_rng = [r["Tag_No"] for r in rows if r["Range_Open"] == "Y"]
    checks.append(("Calibration range open in source", len(open_rng), ", ".join(open_rng[:15]) + (" ..." if len(open_rng) > 15 else "")))
    above = [r["Tag_No"] for r in rows if r["Range_Max_barg"] and r["Design_Pressure_Max_barg"] is not None
             and r["Range_Max_barg"] > r["Design_Pressure_Max_barg"] * 1.5 and r["Design_Pressure_Max_barg"] > 0]
    checks.append(("Range max > 1.5 x design pressure (plausibility)", len(above), ", ".join(above[:15])))
    seal_npt = [r["Tag_No"] for r in rows if r["Has_Diaphragm_Seal"] == "Y" and "Flanged" not in r["Process_Connection"]]
    checks.append(("Diaphragm seal with threaded connection (check)", len(seal_npt), ", ".join(seal_npt)))
    open_des = [r["Tag_No"] for r in rows if r["Design_Open"] == "Y"]
    checks.append(("Design values open in source", len(open_des), ", ".join(open_des)))
    placeholder = [r["Tag_No"] for r in rows if "X" in r["Process_Line"].split("-")[-1] or r["Process_Line"].startswith("X")]
    checks.append(("Line number incomplete in source (X placeholder)", len(placeholder), ", ".join(placeholder)))
    leftovers = [r["Tag_No"] for r in rows for k, v in r.items()
                 if k != "Tag_Original" and isinstance(v, str) and IDENT_RE and IDENT_RE.search(v)]
    checks.append(("Identifying codes left after anonymisation", len(leftovers), ", ".join(sorted(set(leftovers)))))
    return checks


# ---------------------------------------------------------------- minimal xlsx writer (stdlib only)
def col_letter(i):
    s = ""
    i += 1
    while i:
        i, r = divmod(i - 1, 26)
        s = chr(65 + r) + s
    return s


def sheet_xml(table):
    out = ['<?xml version="1.0" encoding="UTF-8" standalone="yes"?>',
           '<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">',
           '<sheetViews><sheetView workbookViewId="0"><pane ySplit="1" topLeftCell="A2" activePane="bottomLeft" state="frozen"/></sheetView></sheetViews>',
           '<cols>' + "".join(
               f'<col min="{i + 1}" max="{i + 1}" width="{min(max(len(str(r[i])) if i < len(r) and r[i] is not None else 0 for r in table) + 2, 45)}" customWidth="1"/>'
               for i in range(len(table[0]))) + '</cols>',
           '<sheetData>']
    for ri, row in enumerate(table, start=1):
        out.append(f'<row r="{ri}">')
        for ci, v in enumerate(row):
            ref = f"{col_letter(ci)}{ri}"
            style = ' s="1"' if ri == 1 else ""
            if v is None or v == "":
                continue
            if isinstance(v, (int, float)) and not isinstance(v, bool):
                out.append(f'<c r="{ref}"{style}><v>{v}</v></c>')
            else:
                out.append(f'<c r="{ref}" t="inlineStr"{style}><is><t xml:space="preserve">{escape(str(v))}</t></is></c>')
        out.append("</row>")
    out.append(f'</sheetData><autoFilter ref="A1:{col_letter(len(table[0]) - 1)}{len(table)}"/></worksheet>')
    return "".join(out)


def write_xlsx(path, sheets):
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("[Content_Types].xml",
                   '<?xml version="1.0" encoding="UTF-8"?><Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
                   '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
                   '<Default Extension="xml" ContentType="application/xml"/>'
                   '<Override PartName="/xl/workbook.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/>'
                   '<Override PartName="/xl/styles.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.styles+xml"/>'
                   + "".join(f'<Override PartName="/xl/worksheets/sheet{i}.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/>'
                             for i in range(1, len(sheets) + 1)) + "</Types>")
        z.writestr("_rels/.rels",
                   '<?xml version="1.0" encoding="UTF-8"?><Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
                   '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="xl/workbook.xml"/></Relationships>')
        z.writestr("xl/workbook.xml",
                   '<?xml version="1.0" encoding="UTF-8"?><workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" '
                   'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships"><sheets>'
                   + "".join(f'<sheet name="{escape(n)}" sheetId="{i}" r:id="rId{i}"/>' for i, (n, _) in enumerate(sheets, 1))
                   + "</sheets></workbook>")
        z.writestr("xl/_rels/workbook.xml.rels",
                   '<?xml version="1.0" encoding="UTF-8"?><Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
                   + "".join(f'<Relationship Id="rId{i}" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" Target="worksheets/sheet{i}.xml"/>'
                             for i in range(1, len(sheets) + 1))
                   + f'<Relationship Id="rId{len(sheets) + 1}" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/styles" Target="styles.xml"/></Relationships>')
        z.writestr("xl/styles.xml",
                   '<?xml version="1.0" encoding="UTF-8"?><styleSheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">'
                   '<fonts count="2"><font><sz val="11"/><name val="Calibri"/></font><font><b/><sz val="11"/><name val="Calibri"/></font></fonts>'
                   '<fills count="2"><fill><patternFill patternType="none"/></fill><fill><patternFill patternType="gray125"/></fill></fills>'
                   '<borders count="1"><border/></borders><cellStyleXfs count="1"><xf/></cellStyleXfs>'
                   '<cellXfs count="2"><xf/><xf fontId="1" applyFont="1"/></cellXfs></styleSheet>')
        for i, (_, table) in enumerate(sheets, 1):
            z.writestr(f"xl/worksheets/sheet{i}.xml", sheet_xml(table))


# ---------------------------------------------------------------- main
def main(text_file, out_dir, private_dir=None):
    text = open(text_file, encoding="utf-8").read()
    pages = re.split(r"=====PAGE \d+=====", text)[1:]
    rows = [parse_page(p) for p in pages if "Tag Number" in p and "Design Press." in p]
    rows.sort(key=lambda r: r["Tag_No"])
    os.makedirs(out_dir, exist_ok=True)

    header = [c for c, _, _ in COLUMNS]
    index = [header] + [[r[c] for c in header] for r in rows]
    dictionary = [["Field", "Description", "Example"]] + [[c, d, e] for c, d, e in COLUMNS]
    checks = validate(rows)
    validation = [["Check", "Count", "Details"]] + [list(c) for c in checks]
    write_xlsx(os.path.join(out_dir, "Instrument_Index_Rev01_parsed.xlsx"),
               [("Instrument_Index", index), ("Data_Dictionary", dictionary), ("Validation", validation)])
    with open(os.path.join(out_dir, "Instrument_Index_Rev01_parsed.csv"), "w", newline="", encoding="utf-8") as f:
        csv.writer(f).writerows(index)

    if private_dir:
        os.makedirs(private_dir, exist_ok=True)
        with open(os.path.join(private_dir, "Tag_Mapping_CONFIDENTIAL.csv"), "w", newline="", encoding="utf-8") as f:
            csv.writer(f).writerows([["Tag_Original", "Tag_No"]] + [[r["Tag_Original"], r["Tag_No"]] for r in rows])

    for c in checks:
        print(f"{c[0]:<50} {c[1]:>5}  {c[2][:110]}")
    return rows


if __name__ == "__main__":
    main(*sys.argv[1:])
