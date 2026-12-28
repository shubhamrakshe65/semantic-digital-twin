"""The Semantic Digital Twin pipeline for one revision step (Rev 01 -> Rev 02).

1 load Rev 01, Rev 02, catalogue and procurement data into SQLite (source of truth, revision history)
2 compare revisions (engineering properties after unit normalisation; descriptive text separately)
3 check every changed tag against its selected model (rules R1-R9)
4 generate the RDF graph from SQLite and trace impacted tags to BOM line / PO with SPARQL
5 build a NetworkX graph of the impact paths (also used for propagation and visualisation)
6 committed value and change exposure per BOM/PO line (each line counted once)
"""
import os
import sqlite3
import sys
import time

import networkx as nx
import pandas as pd

from . import config
from .rules import RULES, check_rules, failed
from .semantic import build_graph, trace

sys.path.insert(0, os.path.join(config.ROOT, "prototype", "02_catalogue"))


def _num(v):
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


def load_frames():
    cat = pd.read_csv(config.CATALOGUE)
    bom = pd.read_csv(config.BOM_CSV, dtype={"PO_No": str, "PO_Line": str}).fillna("")
    tb = pd.read_csv(config.TAG_BOM_CSV)
    return cat, bom, tb


def store(rev01, rev02, cat, bom, tb, db=config.DB):
    """write everything to SQLite (tag revisions kept side by side = revision history)"""
    con = sqlite3.connect(db)
    a, b = rev01.copy(), rev02.copy()
    a["Rev"], b["Rev"] = "01", "02"
    pd.concat([a, b]).to_sql("tag_revision", con, if_exists="replace", index=False)
    cat.to_sql("model", con, if_exists="replace", index=False)
    bom.to_sql("bom_po_line", con, if_exists="replace", index=False)
    tb.to_sql("tag_bom", con, if_exists="replace", index=False)
    con.commit()
    return con


def read_revision(con, rev):
    return pd.read_sql("SELECT * FROM tag_revision WHERE Rev = ?", con, params=(rev,)).drop(columns="Rev").fillna("")


def compare(r1, r2):
    """revision comparison: returns dict tag -> {"kind": changed/added/deleted, "fields": [...], "editorial": [...]}"""
    a, b = r1.set_index("Tag_No"), r2.set_index("Tag_No")
    out = {}
    for t in sorted(set(a.index) - set(b.index)):
        out[t] = {"kind": "deleted", "fields": [], "editorial": []}
    for t in sorted(set(b.index) - set(a.index)):
        out[t] = {"kind": "added", "fields": [], "editorial": []}
    for t in sorted(set(a.index) & set(b.index)):
        x, y = a.loc[t], b.loc[t]
        eng, edi = [], []
        for f in config.ENGINEERING_FIELDS:
            u, v = x.get(f, ""), y.get(f, "")
            if f in config.NUMERIC_FIELDS:
                nu, nv = _num(u), _num(v)
                if nu is None or nv is None:
                    diff = (nu is None) != (nv is None)
                else:
                    diff = abs(nu - nv) > config.REL_TOL * max(abs(nu), abs(nv), 1e-9)
            else:
                diff = str(u).strip() != str(v).strip()
            if diff:
                eng.append({"field": f, "old": u, "new": v})
        for f in config.DESCRIPTIVE_FIELDS:
            if str(x.get(f, "")) != str(y.get(f, "")):
                edi.append(f)
        if eng:
            out[t] = {"kind": "changed", "fields": eng, "editorial": edi}
        elif edi:
            out[t] = {"kind": "editorial", "fields": [], "editorial": edi}
    return out


def suggest_model(tag_row, cat):
    """cheapest configuration of the awarded vendor that passes all rules (catalogue families)"""
    try:
        import select_models as sm
    except ImportError:
        return None
    fams = sm.read_csv(os.path.join(config.ROOT, "prototype", "02_catalogue", "catalogue_families.csv"))
    prices = {(p["Vendor"], p["Family_Type"]): p for p in sm.read_csv(os.path.join(config.ROOT, "prototype", "02_catalogue", "price_assumptions.csv"))}
    ftype = "seal" if tag_row.get("Has_Diaphragm_Seal") == "Y" else "conventional"
    material = sm.MATERIAL_EQUIV.get(tag_row.get("Wetted_Material"), tag_row.get("Wetted_Material"))
    nace = tag_row.get("Sour_Service") == "Y"
    sil = int(_num(tag_row.get("SIL_Required")) or 0) > 0
    for cfg in sm.candidates(fams, ftype, "A", material, nace, sil, prices):
        if not failed(check_rules(tag_row, cfg)):
            return cfg["Model_ID"], float(cfg["Unit_Price_EUR"])
    return None


def run(rev01, rev02, factors=None, db=config.DB, with_graph=True):
    """run the twin for one revision step; returns a result dict (all tables as DataFrames)"""
    t0 = time.perf_counter()
    factors = factors or config.STATUS_FACTORS
    cat, bom, tb = load_frames()
    con = store(rev01, rev02, cat, bom, tb, db)
    r1, r2 = read_revision(con, "01"), read_revision(con, "02")
    con.close()
    model_of = dict(zip(r1.Tag_No, r1.Selected_Model))       # model stays as procured (Rev 01 selection)
    catd = cat.set_index("Model_ID").to_dict("index")
    diff = compare(r1, r2)

    checks, impacted = [], {}
    r2i = r2.set_index("Tag_No")
    for t, d in diff.items():
        if d["kind"] == "editorial":
            continue
        row = {"Tag_No": t, "Change": d["kind"], "Changed_Fields": ", ".join(x["field"] for x in d["fields"]),
               "Model_ID": model_of.get(t, ""), "Result": "", "Failed_Rules": "", "Detail": "", "Suggested_Model": "", "Suggested_Price_EUR": None}
        if d["kind"] == "deleted":
            row["Result"] = "deleted"
            impacted[t] = "deleted"
        elif d["kind"] == "added":
            row["Result"] = "new requirement"
            s = suggest_model(r2i.loc[t].to_dict() | {"Tag_No": t}, cat)
            if s:
                row["Suggested_Model"], row["Suggested_Price_EUR"] = s
        else:
            cfg = catd[model_of[t]]
            cfg = dict(cfg, Model_ID=model_of[t])
            res = check_rules(r2i.loc[t].to_dict(), cfg)
            f = failed(res)
            hold = [k for k in RULES if res[k][0] is None]
            row["Result"] = "fail" if f else ("provisional" if hold else "pass")
            row["Failed_Rules"] = ", ".join(f)
            row["Detail"] = "; ".join(f"{k}: {res[k][1]}" for k in f)
            if f:
                impacted[t] = "fail"
                s = suggest_model(r2i.loc[t].to_dict() | {"Tag_No": t}, cat)
                if s:
                    row["Suggested_Model"], row["Suggested_Price_EUR"] = s
                else:
                    row["Suggested_Model"] = "none in catalogue"
        checks.append(row)
    checks = pd.DataFrame(checks, columns=["Tag_No", "Change", "Changed_Fields", "Model_ID", "Result", "Failed_Rules", "Detail",
                                           "Suggested_Model", "Suggested_Price_EUR"])

    # semantic layer: graph of the current revision (+ deleted tags, which are still on order)
    tags_for_graph = pd.concat([r2, r1[r1.Tag_No.isin([t for t, k in impacted.items() if k == "deleted"])]])
    g = build_graph(tags_for_graph, cat, bom, tb) if with_graph else None
    paths = trace(g, sorted(impacted)) if with_graph else []

    # NetworkX impact graph tag -> model -> BOM line -> PO
    G = nx.DiGraph()
    for p in paths:
        G.add_node(p["tag"], kind="tag", reason=impacted[p["tag"]])
        G.add_node(p["model"], kind="model"); G.add_node(p["bom"], kind="bom", status=p["status"])
        G.add_edge(p["tag"], p["model"], rel="hasSelectedModel")
        G.add_edge(p["tag"], p["bom"], rel="procuredIn")
        G.add_edge(p["bom"], p["model"], rel="forModel")
        if p["po"]:
            G.add_node(p["po"], kind="po"); G.add_edge(p["bom"], p["po"], rel="orderedOn")

    # cost exposure: one row per BOM/PO line, affected quantity = number of impacted tags on it
    lines = {}
    for p in paths:
        ln = lines.setdefault(p["bom"], {"BOM_Line": p["bom"], "PO_No": p["po"], "PO_Line": p["poLine"], "Model_ID": p["model"],
                                         "Status": p["status"], "Unit_Price_EUR": float(p["price"]), "Affected_Qty": 0, "Tags": []})
        ln["Affected_Qty"] += 1
        ln["Tags"].append(p["tag"])
    lines = pd.DataFrame(list(lines.values()), columns=["BOM_Line", "PO_No", "PO_Line", "Model_ID", "Status", "Unit_Price_EUR", "Affected_Qty", "Tags"])
    if len(lines):
        lines["Committed_EUR"] = lines.Affected_Qty * lines.Unit_Price_EUR
        lines["Status_Factor"] = lines.Status.map(factors)
        lines["Exposure_EUR"] = lines.Committed_EUR * lines.Status_Factor
        lines["Tags"] = lines.Tags.apply(lambda x: ", ".join(sorted(x)))
        lines = lines.sort_values("BOM_Line").reset_index(drop=True)
    else:
        lines = lines.assign(Committed_EUR=[], Status_Factor=[], Exposure_EUR=[])
    added_value = float(checks.loc[checks.Change == "added", "Suggested_Price_EUR"].fillna(0).sum()) if len(checks) else 0.0
    elapsed = time.perf_counter() - t0
    return {"diff": diff, "checks": checks, "lines": lines, "graph": g, "nx": G, "elapsed_s": elapsed,
            "committed_eur": float(lines.Committed_EUR.sum()) if len(lines) else 0.0,
            "exposure_eur": float(lines.Exposure_EUR.sum()) if len(lines) else 0.0,
            "added_procurement_eur": added_value,
            "editorial_tags": sorted(t for t, d in diff.items() if d["kind"] == "editorial")}
