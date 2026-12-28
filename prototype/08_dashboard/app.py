"""
Dashboard of the Semantic Digital Twin (Streamlit + Plotly).

Start (from the project folder):  .venv/bin/streamlit run prototype/08_dashboard/app.py

Source of Rev 02:
  - a scenario S1-S12 (data/scenarios/Sxx), or
  - the live working file data/Instrument_Index_Rev02_working.csv: edit it (Excel / text editor) and save;
    the dashboard checks the file every few seconds and recalculates automatically (shadow -> twin behaviour).
What-if: change status factors in the sidebar, or change values of one tag in the What-if tab.
"""
import os
import sys

import networkx as nx
import pandas as pd
import plotly.graph_objects as go
import streamlit as st

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
from sdt import config, twin  # noqa: E402
from sdt.rules import RULE_NAMES, RULES, check_rules, failed  # noqa: E402

BLUE, ORANGE, GREY = "#257de0", "#f47230", "#9c9c9c"
SEQ = ["#c6dcf7", "#8bb8ee", "#4f94e4", "#1d5fae"]
WORKING = os.path.join(config.DATA, "Instrument_Index_Rev02_working.csv")

st.set_page_config(page_title="Semantic Digital Twin - Pressure Transmitters", layout="wide")


@st.cache_data
def rev01():
    return pd.read_csv(config.INDEX_REV01, dtype=str).fillna("")


@st.cache_data
def rev02(path, mtime):          # mtime in the key -> recalculated when the file is saved
    return pd.read_csv(path, dtype=str).fillna("")


@st.cache_data
def run_twin(path, mtime, factors):
    res = twin.run(rev01(), rev02(path, mtime), factors=dict(factors))
    return {k: v for k, v in res.items() if k not in ("graph",)}


def source_path(choice):
    if choice == "Live working file":
        if not os.path.exists(WORKING):
            rev01().assign(Revision="02").to_csv(WORKING, index=False)
        return WORKING
    return os.path.join(config.SCEN, choice[:3], "Instrument_Index_Rev02.csv")


# ----------------------------------------------------------------------------- sidebar
st.sidebar.title("Digital Twin")
scen = [f"S{i:02d}" for i in range(1, 13)]
titles = pd.read_csv(os.path.join(config.SCEN, "ground_truth_summary.csv")).set_index("Scenario").Title.to_dict()
choice = st.sidebar.selectbox("Revision 02 source", ["Live working file"] + [f"{s} {titles.get(s, '')}" for s in scen], index=12)
path = source_path(choice)
st.sidebar.caption(f"Rev 01: real anonymised datasheets (151 tags). Rev 02: `{os.path.relpath(path, config.ROOT)}`")
st.sidebar.subheader("Status factors (what-if)")
factors = {}
for s, f in config.STATUS_FACTORS.items():
    factors[s] = st.sidebar.slider(s, 0, 100, int(f * 100), 5, format="%d %%") / 100
factors = tuple(factors.items())


@st.fragment(run_every="3s")
def watch():
    m = os.path.getmtime(path)
    if st.session_state.get("mtime") not in (None, m):
        st.session_state.mtime = m
        st.rerun()
    st.session_state.mtime = m
    st.sidebar.caption(f"Watching file - last saved {pd.Timestamp(m, unit='s', tz='UTC').tz_convert('Europe/Berlin'):%H:%M:%S}")


watch()
mtime = os.path.getmtime(path)
res = run_twin(path, mtime, factors)
checks, lines = res["checks"], res["lines"]

# ----------------------------------------------------------------------------- header + KPIs
st.title("Change impact: pressure transmitters")
c = st.columns(6)
c[0].metric("Changed tags", int((checks.Change != "editorial").sum()) if len(checks) else 0)
c[1].metric("Failed rule checks", int((checks.Result == "fail").sum()) if len(checks) else 0)
c[2].metric("Affected BOM/PO lines", len(lines))
c[3].metric("Committed value", f"€{res['committed_eur']:,.0f}")
c[4].metric("Change exposure", f"€{res['exposure_eur']:,.0f}")
c[5].metric("Run time", f"{res['elapsed_s']:.2f} s")
if res["editorial_tags"]:
    st.caption("Editorial changes only (no impact): " + ", ".join(res["editorial_tags"]))

tab1, tab2, tab3, tab4, tab5 = st.tabs(["Procurement impact", "Rule checks", "Impact graph", "What-if (one tag)", "Data"])

with tab1:
    l, r = st.columns([3, 2])
    with l:
        st.subheader("Affected BOM / PO lines")
        st.dataframe(lines, hide_index=True, width="stretch",
                     column_config={"Committed_EUR": st.column_config.NumberColumn(format="€%.0f"),
                                    "Exposure_EUR": st.column_config.NumberColumn(format="€%.0f"),
                                    "Status_Factor": st.column_config.NumberColumn(format="%.2f")})
    with r:
        st.subheader("By procurement status")
        if len(lines):
            g = lines.groupby("Status")[["Committed_EUR", "Exposure_EUR"]].sum().reindex(config.STATUS_ORDER).fillna(0)
            fig = go.Figure([go.Bar(name="Committed value", x=g.index, y=g.Committed_EUR, marker_color=SEQ[1],
                                    hovertemplate="%{x}<br>Committed: €%{y:,.0f}<extra></extra>"),
                             go.Bar(name="Change exposure", x=g.index, y=g.Exposure_EUR, marker_color=SEQ[3],
                                    hovertemplate="%{x}<br>Exposure: €%{y:,.0f}<extra></extra>")])
            fig.update_layout(barmode="group", height=330, margin=dict(l=10, r=10, t=10, b=10), yaxis_tickprefix="€",
                              legend=dict(orientation="h", y=1.1), plot_bgcolor="rgba(0,0,0,0)", paper_bgcolor="rgba(0,0,0,0)")
            fig.update_yaxes(gridcolor="rgba(150,150,150,0.25)")
            st.plotly_chart(fig, width="stretch")
        else:
            st.info("No procurement impact.")

with tab2:
    st.subheader("Changed tags checked against their selected model (R1-R9)")
    st.dataframe(checks, hide_index=True, width="stretch")
    with st.expander("Rule definitions"):
        st.table(pd.DataFrame({"Rule": RULES, "Name": [RULE_NAMES[r] for r in RULES]}))

with tab3:
    st.subheader("Tag → model → BOM line → purchase order")
    G = res["nx"]
    if G.number_of_nodes():
        layer = {"tag": 0, "model": 1, "bom": 2, "po": 3}
        for n, d in G.nodes(data=True):
            d["layer"] = layer[d["kind"]]
        pos = nx.multipartite_layout(G, subset_key="layer", align="vertical")
        ex, ey = [], []
        for a, b in G.edges():
            ex += [pos[a][0], pos[b][0], None]; ey += [pos[a][1], pos[b][1], None]
        colors = {"tag": ORANGE, "model": GREY, "bom": BLUE, "po": "#1d5fae"}
        fig = go.Figure([go.Scatter(x=ex, y=ey, mode="lines", line=dict(color="rgba(150,150,150,0.6)", width=1.5), hoverinfo="skip", showlegend=False)])
        for kind in ("tag", "model", "bom", "po"):
            ns = [n for n, d in G.nodes(data=True) if d["kind"] == kind]
            fig.add_trace(go.Scatter(x=[pos[n][0] for n in ns], y=[pos[n][1] for n in ns], mode="markers+text", text=ns,
                                     textposition="middle right" if kind != "po" else "middle left", name=kind.upper(),
                                     marker=dict(size=12, color=colors[kind], line=dict(color="white", width=2)),
                                     hovertext=[f"{n}<br>{G.nodes[n].get('status', G.nodes[n].get('reason', ''))}" for n in ns],
                                     hoverinfo="text"))
        fig.update_xaxes(range=[-1.25, 1.25])
        fig.update_layout(height=max(350, 28 * G.number_of_nodes()), showlegend=True, plot_bgcolor="rgba(0,0,0,0)", paper_bgcolor="rgba(0,0,0,0)", legend=dict(orientation="h", y=1.05),
                          xaxis=dict(visible=False), yaxis=dict(visible=False), margin=dict(l=10, r=10, t=10, b=10))
        st.plotly_chart(fig, width="stretch")
    else:
        st.info("No impacted tags.")

with tab4:
    st.subheader("What-if: change one tag and check it immediately")
    r2 = rev02(path, mtime)
    tag = st.selectbox("Tag", r2.Tag_No.tolist())
    row = r2.set_index("Tag_No").loc[tag].to_dict()
    model = dict(zip(rev01().Tag_No, rev01().Selected_Model)).get(tag, "")
    cat = pd.read_csv(config.CATALOGUE).set_index("Model_ID")
    a, b, c3 = st.columns(3)
    dp = a.number_input("Design pressure bar(g)", value=float(row["Design_Pressure_Max_barg"] or 0), step=0.5)
    dt = b.number_input("Design temperature °C", value=float(row["Design_Temp_Max_C"] or 0), step=5.0)
    rmax = c3.number_input("Range max bar(g)", value=float(row["Range_Max_barg"] or 0), step=0.5)
    a, b, c3 = st.columns(3)
    sour = a.selectbox("Sour service", ["N", "Y"], index=["N", "Y"].index(row["Sour_Service"] or "N"))
    sil = b.selectbox("SIL required", ["0", "1", "2", "3"], index=["0", "1", "2", "3"].index(row["SIL_Required"] or "0"))
    gas = c3.selectbox("Gas group", ["IIA&IIB", "IIC"], index=["IIA&IIB", "IIC"].index(row["Gas_Group"] if row["Gas_Group"] in ("IIA&IIB", "IIC") else "IIA&IIB"))
    new = dict(row, Design_Pressure_Max_barg=dp, Design_Temp_Max_C=dt, Range_Max_barg=rmax, Sour_Service=sour, SIL_Required=sil, Gas_Group=gas)
    if model in cat.index:
        out = check_rules(new, dict(cat.loc[model], Model_ID=model))
        f = failed(out)
        st.markdown(f"**Selected model:** `{model}` → " + ("**FAIL** (" + ", ".join(f) + ")" if f else "**all applicable rules pass**"))
        st.dataframe(pd.DataFrame([{"Rule": k, "Name": RULE_NAMES[k], "Result": {True: "pass", False: "FAIL", None: "not checkable"}.get(v[0], v[0]),
                                    "Detail": v[1]} for k, v in out.items()]), hide_index=True, width="stretch")
        if f:
            s = twin.suggest_model(new, cat)
            bom = pd.read_csv(config.BOM_CSV, dtype=str).fillna("").set_index("BOM_Line")
            bl = dict(pd.read_csv(config.TAG_BOM_CSV).values).get(tag)
            if bl:
                ln = bom.loc[bl]
                fac = dict(factors)[ln.Status]
                st.markdown(f"**Procurement:** {bl} / {ln.PO_No or 'not ordered'} · status *{ln.Status}* · unit price €{float(ln.Unit_Price_EUR):,.0f} "
                            f"→ change exposure **€{float(ln.Unit_Price_EUR) * fac:,.0f}** (factor {fac:.0%})")
            st.markdown(f"**Suggested replacement:** `{s[0]}` (€{s[1]:,.0f})" if s else "**Suggested replacement:** none in catalogue")
    else:
        st.warning("Tag has no selected model (new tag).")

with tab5:
    st.subheader("Revision 02 used")
    st.dataframe(rev02(path, mtime), hide_index=True, width="stretch")
