"""
Write results/overview.html: one page with the main results and figures, readable in any web browser
(no Python needed to look at it). Run after evaluate.py, further_analyses.py and make_figures.py.
"""
import html
import os
import sys

import pandas as pd

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
from sdt import config  # noqa: E402

R = config.RESULTS


def num(v, d=2):
    if pd.isna(v):
        return "n/a"
    return f"{v:,.{d}f}"


def table(df):
    head = "".join(f"<th>{html.escape(str(c))}</th>" for c in df.columns)
    rows = "".join("<tr>" + "".join(f"<td>{html.escape(str(v))}</td>" for v in r) + "</tr>" for r in df.itertuples(index=False))
    return f"<table><thead><tr>{head}</tr></thead><tbody>{rows}</tbody></table>"


def main():
    m = pd.read_csv(os.path.join(R, "metrics_per_scenario.csv"))
    b = pd.read_csv(os.path.join(R, "baseline_comparison.csv")).set_index("Scenario")
    a = m.set_index("Scenario").loc["All"]
    ba = b.loc["All"]

    summary = pd.DataFrame([
        ["Change detection precision / recall", f"{a.Detect_Precision:.2f} / {a.Detect_Recall:.2f}",
         f"{ba.B_Detect_Precision:.2f} / {ba.B_Detect_Recall:.2f}"],
        ["Unsuitable tags found (check precision / recall)", f"{a.Check_Precision:.2f} / {a.Check_Recall:.2f}", "no technical check"],
        ["Traceability (affected order lines found)", f"{a.Traceability:.2f}",
         f"{ba.B_Traceability:.2f}, plus {int(ba.B_Lines_Not_Affected)} lines not affected"],
        ["Change exposure vs. ground truth", f"EUR {a.Exposure_EUR:,.0f} vs. {a.Exposure_GT_EUR:,.0f} ({a.Exposure_Dev_Pct * 100:+.1f} %)",
         f"only value of all traced items: EUR {ba.B_Value_Under_Review_EUR:,.0f}"],
        ["Manual steps", f"{int(a.Manual_Steps)}", f"{int(ba.B_Manual_Steps)}"],
        ["Run time per scenario (median)", f"{a.Time_s:.2f} s", "-"],
    ], columns=["Metric (S1 to S12, pooled)", "Semantic Digital Twin", "Document-based baseline"])

    per = m[m.Scenario != "All"].copy()
    per = pd.DataFrame({
        "Scenario": per.Scenario, "Title": per.Title,
        "Detect. precision": per.Detect_Precision.map(num), "Detect. recall": per.Detect_Recall.map(num),
        "Check precision": per.Check_Precision.map(num), "Check recall": per.Check_Recall.map(num),
        "Traceability": per.Traceability.map(num),
        "Exposure [EUR]": per.Exposure_EUR.map(lambda v: num(v, 1)), "Ground truth [EUR]": per.Exposure_GT_EUR.map(lambda v: num(v, 1)),
        "Time [s]": per.Time_s.map(num),
        "Impact report": [f'<a href="{s}/impact_report.xlsx">{s}/impact_report.xlsx</a>' for s in per.Scenario],
    })
    per_html = table(per.drop(columns=["Impact report"]))
    links = " &middot; ".join(per["Impact report"])

    extra = ""
    lc = os.path.join(R, "late_change.csv")
    if os.path.exists(lc):
        d = pd.read_csv(lc)
        d = pd.DataFrame({"Scenario": d.Scenario, "Lines": d.Lines.astype(int), "Before ordering": d["All_Not ordered"].map(lambda v: num(v, 1)),
                          "Actual stage": d.Actual_EUR.map(lambda v: num(v, 1)), "One stage later": d.One_Stage_Later_EUR.map(lambda v: num(v, 1)),
                          "After delivery": d.All_Delivered.map(lambda v: num(v, 1))})
        extra += "<h2>Cost of a late change (exposure in EUR)</h2>" + table(d)
    r10 = os.path.join(R, "r10_extension.csv")
    if os.path.exists(r10):
        d = pd.read_csv(r10)
        d = pd.DataFrame({"Rule set": d.Rule_Set, "Found / missed": d.TP.astype(str) + " / " + d.FN.astype(str), "False alarms": d.FP,
                          "Check recall": d.Check_Recall.map(num), "Traceability": d.Traceability.map(num),
                          "Exposure deviation": (d.Exposure_Dev_Pct * 100).map(lambda v: f"{v:+.1f} %")})
        extra += "<h2>Extension test: accuracy rule R10</h2>" + table(d)

    figs = [("fig_review.png", "Tags passed on for action: baseline, twin and ground truth"),
            ("fig_manual_steps.png", "Manual steps per scenario"),
            ("fig_exposure.png", "Cost exposure by procurement status (S12)"),
            ("fig_tornado.png", "Sensitivity of the exposure to the status factors (S12)"),
            ("fig_margin.png", "Tags that become unsuitable when the design pressure increases")]
    fig_html = "".join(f'<figure><img src="figures/{f}" alt="{html.escape(t)}"><figcaption>{html.escape(t)}</figcaption></figure>'
                       for f, t in figs if os.path.exists(os.path.join(R, "figures", f)))

    page = f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"><title>Semantic Digital Twin: results</title>
<style>
body {{ font-family: Georgia, 'Times New Roman', serif; max-width: 1100px; margin: 2em auto; padding: 0 1em; color: #2f2f2f; }}
h1 {{ font-size: 1.6em; margin-bottom: .2em; }} h2 {{ font-size: 1.2em; margin-top: 2em; border-bottom: 1px solid #ddd; padding-bottom: .2em; }}
p.sub {{ color: #6b6b6b; margin-top: 0; }}
table {{ border-collapse: collapse; width: 100%; font-size: .9em; margin: .6em 0; }}
th, td {{ border: 1px solid #d0d0d0; padding: 4px 8px; text-align: left; }} th {{ background: #eef2f6; }}
figure {{ margin: 1.5em 0; }} img {{ max-width: 100%; }} figcaption {{ font-size: .9em; color: #6b6b6b; }}
</style></head><body>
<h1>Semantic Digital Twin for pressure transmitter change impact</h1>
<p class="sub">151 anonymised pressure transmitters, 12 change scenarios, compared with a document-based baseline.
Generated by prototype/07_evaluation/make_overview.py.</p>
<h2>Main results</h2>{table(summary)}
<h2>Results per scenario</h2>{per_html}
<p>Impact reports: {links}</p>
<h2>Figures</h2>{fig_html}
{extra}
</body></html>
"""
    with open(os.path.join(R, "overview.html"), "w", encoding="utf-8") as f:
        f.write(page)
    print("written:", os.path.join(R, "overview.html"))


if __name__ == "__main__":
    main()
