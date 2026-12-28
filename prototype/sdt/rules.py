"""Engineering rules R1-R9: is a tag (its requirements) suitable for a catalogue configuration?

check_rules(tag, cfg) -> {rule: (status, detail)} with status True (pass), False (fail),
None (not checkable: value missing) or "n/a" (not applicable).
"""
import re

MATERIAL_EQUIV = {"SS316": "316L", "SS316L": "316L", "316L": "316L", "Hastelloy C276": "C276", "C276": "C276"}
GAS_GROUP_RANK = {"IIA": 1, "IIB": 2, "IIA&IIB": 2, "IIC": 3}
OVERPRESSURE_MARGIN = 1.1          # R2 margin (assumption, thesis Section 4.7)
# R10 (accuracy) was added after the evaluation as an extension test (thesis Section 5.7);
# it is off by default so that the evaluated rule set R1-R9 is unchanged.
EXTRA_RULES = set()
RULES = ["R1", "R2", "R3", "R4", "R5", "R6", "R7", "R8", "R9"]
RULE_NAMES = {"R1": "Pressure rating", "R2": "Overpressure", "R3": "Measuring range", "R4": "Process temperature",
              "R5": "Sour service (NACE)", "R6": "Wetted material", "R7": "Process connection",
              "R8": "Hazardous area (Ex)", "R9": "Functional safety (SIL)", "R10": "Accuracy"}


def fnum(v):
    try:
        if v is None or v == "":
            return None
        return float(v)
    except (TypeError, ValueError):
        return None


def _size_class(text):
    """'1 1/2" 300# RF' or '1 1/2" Cl.300 RF' -> ('1 1/2"', 300)"""
    text = text or ""
    size = re.match(r'\s*([\d /]+")', text)
    cls = re.search(r"(?:Cl\.|Class\s*)(\d+)|(\d+)#", text)
    return (size.group(1).strip() if size else None,
            int(cls.group(1) or cls.group(2)) if cls else None)


def check_rules(tag, cfg):
    res = {}
    dp, dt = fnum(tag.get("Design_Pressure_Max_barg")), fnum(tag.get("Design_Temp_Max_C"))
    rmin, rmax = fnum(tag.get("Range_Min_barg")), fnum(tag.get("Range_Max_barg"))
    mwp, opl = float(cfg["MWP_bar"]), float(cfg["OPL_bar"])
    lrl, url = float(cfg["LRL_bar"]), float(cfg["URL_bar"])
    tmin, tmax = float(cfg["Temp_Min_C"]), float(cfg["Temp_Max_C"])

    res["R1"] = (None, "design pressure missing") if dp is None else (dp <= mwp, f"{dp:g} <= {mwp:g} bar")
    res["R2"] = (None, "design pressure missing") if dp is None else (
        dp * OVERPRESSURE_MARGIN <= opl, f"{dp:g} x {OVERPRESSURE_MARGIN} <= {opl:g} bar")
    res["R3"] = (None, "range missing") if rmax is None else (
        rmax <= url and (rmin or 0) >= lrl, f"{rmin:g}..{rmax:g} within {lrl:g}..{url:g} bar")
    if tag.get("Has_Diaphragm_Seal") != "Y" and tag.get("Manifold"):
        res["R4"] = ("n/a", "remote-mounted via impulse line and manifold")
    else:
        res["R4"] = (None, "design temperature missing") if dt is None else (
            tmin <= dt <= tmax, f"{dt:g} within {tmin:g}..{tmax:g} C")
    res["R5"] = (tag.get("Sour_Service") != "Y" or cfg["NACE_Compliant"] == "Y",
                 f"sour={tag.get('Sour_Service')}, NACE={cfg['NACE_Compliant']}")
    need = MATERIAL_EQUIV.get(tag.get("Wetted_Material"), tag.get("Wetted_Material"))
    sat = cfg.get("Satisfies") or ("316L;C276" if cfg["Wetted_Material"] == "C276" else "316L")
    res["R6"] = (need in sat.split(";"), f"{need} required, {cfg['Wetted_Material']} offered")
    seal_tag, seal_cfg = tag.get("Has_Diaphragm_Seal") == "Y", cfg["Family_Type"] == "seal"
    if seal_cfg:
        want = _size_class(tag.get("Seal_Size_Rating_Face"))
        have = _size_class(cfg["Process_Connection"])
        ok = seal_tag and "Flanged" in (tag.get("Process_Connection") or "") and want == have
        res["R7"] = (ok, f"{tag.get('Process_Connection')} / {tag.get('Seal_Size_Rating_Face') or '-'} vs {cfg['Process_Connection']}")
    else:
        ok = (not seal_tag) and tag.get("Process_Connection") == cfg["Process_Connection"]
        res["R7"] = (ok, f"{tag.get('Process_Connection')} vs {cfg['Process_Connection']}")
    zone = int(fnum(tag.get("Hazardous_Area_Zone")) or 0)
    res["R8"] = (zone >= int(cfg["Ex_Zone_Min"]) and
                 GAS_GROUP_RANK.get(tag.get("Gas_Group"), 9) <= GAS_GROUP_RANK.get(cfg["Gas_Group"], 0),
                 f"zone {zone} {tag.get('Gas_Group')} vs {cfg['Ex_Protection']} {cfg['Gas_Group']}")
    sil = int(fnum(tag.get("SIL_Required")) or 0)
    res["R9"] = (sil <= int(float(cfg["SIL_Capability"])), f"SIL {sil} required, {cfg['SIL_Capability']} capable")
    if "R10" in EXTRA_RULES:
        need, have = _pct(tag.get("Accuracy")), _pct(cfg.get("Accuracy"))
        res["R10"] = (None, "accuracy missing") if need is None or have is None else (
            have <= need, f"+-{have:g} % offered, +-{need:g} % required")
    return res


def _pct(v):
    """'+-0.04%' or '0.035%' -> 0.04 / 0.035"""
    m = re.search(r"(\d+(?:\.\d+)?)", str(v or ""))
    return float(m.group(1)) if m else None


def failed(res):
    return [k for k, (ok, _) in res.items() if ok is False]
