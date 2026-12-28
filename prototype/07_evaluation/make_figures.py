"""Figures for thesis Chapter 5 (vector PDF + PNG in results/figures/; also copied to THESIS_LATEX/figures/ if that folder exists)."""
import os
import shutil
import sys

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import pandas as pd  # noqa: E402

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
from sdt import config  # noqa: E402

# neutral print style: muted slate blue + warm stone, Times (as the thesis body), light grid, no outlines
TWIN, BASE = "#7F9BB6", "#D9CFBE"            # Digital Twin = slate blue, Baseline = stone
BLUE, ORANGE = TWIN, BASE
SEQ = ["#EEF2F6", "#DCE4EC", "#A9BCCF", "#7F9BB6"]
TEXT, TEXT2, GRID = "#2F2F2F", "#6B6B6B", "#E4E4E4"
plt.rcParams.update({"font.family": "serif", "font.serif": ["Times New Roman", "Times", "DejaVu Serif"], "font.size": 9,
                     "mathtext.fontset": "stix", "axes.edgecolor": "#8A8A8A", "axes.linewidth": 0.6,
                     "axes.labelcolor": TEXT, "xtick.color": TEXT, "ytick.color": TEXT,
                     "xtick.major.width": 0.6, "ytick.major.width": 0.6, "xtick.major.size": 3, "ytick.major.size": 3,
                     "axes.spines.top": False, "axes.spines.right": False,
                     "axes.grid": True, "axes.grid.axis": "y", "grid.color": GRID, "grid.linewidth": 0.6, "axes.axisbelow": True,
                     "legend.frameon": False, "pdf.fonttype": 42})
EDGE = dict(edgecolor="none", linewidth=0)
OUT = [os.path.join(config.RESULTS, "figures"), os.path.join(config.ROOT, "THESIS_LATEX", "figures")]
THESIS = os.path.isdir(OUT[1])   # the thesis sources are not part of the code repository


def save(fig, name):
    os.makedirs(OUT[0], exist_ok=True)
    p = os.path.join(OUT[0], name)
    fig.savefig(p, bbox_inches="tight")
    fig.savefig(p.replace(".pdf", ".png"), bbox_inches="tight", dpi=200)
    if THESIS:
        shutil.copy(p, os.path.join(OUT[1], name))
    plt.close(fig)


def main():
    m = pd.read_csv(os.path.join(config.RESULTS, "metrics_per_scenario.csv"))
    b = pd.read_csv(os.path.join(config.RESULTS, "baseline_comparison.csv"))
    m, b = m[m.Scenario != "All"], b[b.Scenario != "All"]
    lab = [s.replace("S0", "S") for s in m.Scenario]
    x = list(range(len(lab)))
    w = 0.38

    # Figure: tags sent to review (baseline) vs tags reported as impacted (twin) vs truly impacted tags (ground truth)
    import json
    base, twin, truth = [], [], []
    for sid in m.Scenario:
        g = json.load(open(os.path.join(config.SCEN, sid, "ground_truth.json"), encoding="utf-8"))
        base.append(len(g["relevant_changed_tags"]) + len(g["editorial_only_tags"]))
        truth.append(len(g["expected_fail"]) + len(g["uncovered_fail"]) + len(g["deleted_tags"]))
        twin.append(int(m.loc[m.Scenario == sid, "Failed"].iloc[0]) + len(g["deleted_tags"]))
    fig, ax = plt.subplots(figsize=(6.3, 1.85))
    ax.bar([i - w / 2 for i in x], base, w, color=ORANGE, label="Baseline: changed tags to review", **EDGE)
    ax.bar([i + w / 2 for i in x], twin, w, color=BLUE, label="Digital Twin: tags reported as impacted", **EDGE)
    for i, (q, p, t) in enumerate(zip(base, twin, truth)):
        ax.text(i - w / 2, max(q, t) + 0.25, str(q), ha="center", va="bottom", fontsize=7, color=TEXT)
        ax.text(i + w / 2, max(p, t) + 0.25, str(p), ha="center", va="bottom", fontsize=7, color=TEXT)
        ax.plot([i - w, i + w], [t, t], color=TEXT, linewidth=1.2, solid_capstyle="butt",
                label="Ground truth: truly impacted tags" if i == 0 else None)
    ax.set_xticks(x, lab, fontsize=8)
    ax.set_ylabel("Number of tags")
    ax.set_ylim(0, max(base) + 2.5)
    ax.legend(fontsize=7.5, loc="upper left", ncol=1)
    save(fig, "fig_review.pdf")

    # Figure: manual steps per scenario
    fig, ax = plt.subplots(figsize=(6.3, 1.7))
    ax.bar([i - w / 2 for i in x], m.Manual_Steps, w, color=BLUE, label="Digital Twin", **EDGE)
    ax.bar([i + w / 2 for i in x], b.B_Manual_Steps, w, color=ORANGE, label="Baseline", **EDGE)
    for i, (p, q) in enumerate(zip(m.Manual_Steps, b.B_Manual_Steps)):
        ax.text(i + w / 2, q + 0.8, str(int(q)), ha="center", fontsize=7, color=TEXT)
        ax.text(i - w / 2, p + 0.8, str(int(p)), ha="center", fontsize=7, color=TEXT)
    ax.set_xticks(x, lab, fontsize=8)
    ax.set_ylabel("Manual steps (look-ups)")
    ax.legend(fontsize=8, loc="upper left")
    save(fig, "fig_manual_steps.pdf")

    # Figure: exposure by procurement status (S12)
    s = pd.read_csv(os.path.join(config.RESULTS, "exposure_by_status_S12.csv")).set_index("Status").reindex(config.STATUS_ORDER)
    fig, ax = plt.subplots(figsize=(6.3, 1.75))
    xs = range(len(s))
    ax.bar([i - w / 2 for i in xs], s.Committed_EUR, w, color=SEQ[1], label="Committed value", **EDGE)
    ax.bar([i + w / 2 for i in xs], s.Exposure_EUR, w, color=SEQ[3], label="Change exposure", **EDGE)
    for i, (c, e, f) in enumerate(zip(s.Committed_EUR, s.Exposure_EUR, config.STATUS_FACTORS.values())):
        ax.text(i - w / 2, c + 120, f"{c:,.0f}", ha="center", fontsize=7, color=TEXT)
        ax.text(i + w / 2, e + 120, f"{e:,.0f}", ha="center", fontsize=7, color=TEXT)
    ax.set_xticks(list(xs), [f"{st}\n(factor {int(f * 100)} %)" for st, f in config.STATUS_FACTORS.items()], fontsize=8)
    ax.set_ylabel("EUR")
    ax.set_ylim(0, max(s.Committed_EUR) * 1.12)
    ax.yaxis.set_major_formatter(matplotlib.ticker.FuncFormatter(lambda v, _: f"{v:,.0f}"))
    ax.legend(fontsize=8, loc="upper left")
    save(fig, "fig_exposure.pdf")

    # Figure: tornado - sensitivity of S12 exposure to each status factor (+-50 %)
    t = pd.read_csv(os.path.join(config.RESULTS, "sensitivity_S12.csv"))
    t["span"] = t.Exposure_High_EUR - t.Exposure_Low_EUR
    t = t.sort_values("span")
    base = t.Exposure_Base_EUR.iloc[0]
    fig, ax = plt.subplots(figsize=(6.3, 1.65))
    ys = range(len(t))
    ax.barh(list(ys), t.Exposure_Low_EUR - base, left=base, color=BLUE, height=0.5, label="Factor $-$50 %", **EDGE)
    ax.barh(list(ys), t.Exposure_High_EUR - base, left=base, color=ORANGE, height=0.5, label="Factor +50 % (max. 100 %)", **EDGE)
    ax.axvline(base, color=TEXT, linewidth=0.8)
    ax.grid(axis="y", visible=False); ax.grid(axis="x", visible=True)
    ax.set_yticks(list(ys), [f"{r.Status} ({int(r.Factor * 100)} %)" for r in t.itertuples()], fontsize=8)
    for i, r in enumerate(t.itertuples()):
        if r.Exposure_Low_EUR != base:
            ax.text(r.Exposure_Low_EUR - 60, i, f"{r.Exposure_Low_EUR:,.0f}", va="center", ha="right", fontsize=7, color=TEXT)
        if r.Exposure_High_EUR != base:
            ax.text(r.Exposure_High_EUR + 60, i, f"{r.Exposure_High_EUR:,.0f}", va="center", ha="left", fontsize=7, color=TEXT)
    for i, r in enumerate(t.itertuples()):
        if r.Exposure_Low_EUR == base and r.Exposure_High_EUR == base:
            ax.text(base + 60, i, "no effect (factor 0 %)", va="center", ha="left", fontsize=7, color=TEXT2)
    
    ax.set_xlabel(f"Total change exposure, scenario S12 (EUR; base {base:,.0f})")
    ax.xaxis.set_major_formatter(matplotlib.ticker.FuncFormatter(lambda v, _: f"{v:,.0f}"))
    ax.set_xlim(base - 4600, base + 1500)
    ax.legend(fontsize=8, loc="lower left", bbox_to_anchor=(0, 0.05))
    save(fig, "fig_tornado.pdf")
    print("figures written:", os.listdir(OUT[0]))



def margin_figure():
    """Section 5.6: tags that would fail R1/R2 if the design pressure of every tag rose by x %"""
    p = os.path.join(config.RESULTS, "margin_curve.csv")
    if not os.path.exists(p):
        return
    c = pd.read_csv(p)
    c = c[c.Increase_Pct <= 100]
    fig, ax = plt.subplots(figsize=(6.3, 1.9))
    ax.step(c.Increase_Pct, c.Tags_Failing, where="post", color=TWIN, linewidth=2)
    for x in (10, 20, 50, 75):
        r = c[c.Increase_Pct == x].iloc[0]
        ax.plot([x], [r.Tags_Failing], "o", color=TWIN, markersize=4)
        left = x in (10, 50)
        ax.annotate(f"{int(r.Tags_Failing)} tags", (x, r.Tags_Failing), xytext=(-5 if left else 0, 5), textcoords="offset points",
                    fontsize=7, color=TEXT, ha="right" if left else "center", va="bottom")
    ax.set_xlabel("Increase of the design pressure of every tag [%]")
    ax.set_ylabel("Tags failing R1 or R2")
    ax.set_xlim(0, 100)
    ax.set_ylim(0, 70)
    ax.set_xticks(range(0, 101, 10))
    save(fig, "fig_margin.pdf")


if __name__ == "__main__":
    main()
    margin_figure()
