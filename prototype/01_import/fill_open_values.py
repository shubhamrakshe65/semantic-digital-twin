"""
Complete the Revision 01 index: give every field that is still open in the source datasheets a value.

The Rev 01 datasheets leave some values open (placeholders written by the engineer while data from the
process licensor or vendor was outstanding). The prototype and the scenarios need a complete Rev 01, so each
open value is filled by a documented, reproducible rule and every filled cell is written to a log.

Input   data/Instrument_Index_Rev01_parsed.csv   result of parse_datasheets.py (open values flagged)
Output  data/Instrument_Index_Rev01.csv          complete Rev 01 (input of select_models.py)
        data/Open_Values_Log.csv                 one row per filled value: tag, field, source entry, value, basis

Rules
  F1  operating and design data open: copied from the most similar tag with complete data
      (same fluid, fluid state and seal type; most words of the service description in common; then nearest tag number).
      The calibration range of that tag is copied as well.
  F2  calibration range open, design pressure in mmWC (sulphur pit tags): 0 to 400 mmWC (twice the design pressure of 200 mmWC).
  F3  calibration range open, other tags: the value written next to the open mark in the source is adopted as final.
  F4  capillary length open: the value written next to the open mark (3 m) is adopted as final.
"""
import os
import re

import pandas as pd

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
DATA = os.path.join(ROOT, "data")
MMWC = 9.80665e-5  # mmWC -> bar
COPY = ["Operating_Pressure_Max_barg", "Operating_Temp_Max_C", "Design_Pressure_Max_barg", "Design_Pressure_Min_barg",
        "Design_Temp_Max_C", "Range_Min_barg", "Range_Max_barg", "Design_Pressure_Orig", "Design_Pressure_Unit_Orig",
        "Range_Orig", "Range_Unit_Orig", "Operating_Pressure_Orig", "Operating_Pressure_Unit_Orig"]


def num(tag):
    return int(re.sub(r"\D", "", tag) or 0)


def words(s):
    return set(re.findall(r"[A-Z]{3,}", s.upper())) - {"FROM"}


def main():
    d = pd.read_csv(os.path.join(DATA, "Instrument_Index_Rev01_parsed.csv"), dtype=str).fillna("")
    log = []
    complete = d[(d.Design_Open == "N") & (d.Range_Open == "N")]
    for i, r in d.iterrows():
        if r.Design_Open == "Y":                                            # F1
            c = complete[(complete.Fluid == r.Fluid) & (complete.Fluid_State == r.Fluid_State)
                         & (complete.Has_Diaphragm_Seal == r.Has_Diaphragm_Seal)]
            c = sorted(c.itertuples(), key=lambda x: (-len(words(x.Service) & words(r.Service)), abs(num(x.Tag_No) - num(r.Tag_No))))
            donor = c[0]
            for f in COPY:
                log.append({"Tag_No": r.Tag_No, "Field": f, "Source_Entry": r[f] or "(open)", "Filled_Value": getattr(donor, f),
                            "Rule": "F1", "Basis": f"copied from {donor.Tag_No} ({donor.Service.strip()})"})
                d.at[i, f] = getattr(donor, f)
        elif r.Range_Open == "Y" and r.Design_Pressure_Unit_Orig == "mmwc":   # F2
            new = {"Range_Min_barg": "0.0", "Range_Max_barg": f"{400 * MMWC:.4f}", "Range_Orig": "0 / 400", "Range_Unit_Orig": "mmwc"}
            for f, v in new.items():
                log.append({"Tag_No": r.Tag_No, "Field": f, "Source_Entry": r[f] + " (open)", "Filled_Value": v,
                            "Rule": "F2", "Basis": "twice the design pressure of 200 mmWC"})
                d.at[i, f] = v
        elif r.Range_Open == "Y":                                           # F3
            log.append({"Tag_No": r.Tag_No, "Field": "Range_Max_barg", "Source_Entry": r.Range_Max_barg + " (open)",
                        "Filled_Value": r.Range_Max_barg, "Rule": "F3", "Basis": "value given in the source adopted"})
        if r.Capillary_Length_m:                                               # F4
            log.append({"Tag_No": r.Tag_No, "Field": "Capillary_Length_m", "Source_Entry": "3 m (open)",
                        "Filled_Value": r.Capillary_Length_m, "Rule": "F4", "Basis": "value given in the source adopted"})
    d = d.drop(columns=["Range_Open", "Design_Open"])
    d.to_csv(os.path.join(DATA, "Instrument_Index_Rev01.csv"), index=False)
    lg = pd.DataFrame(log)
    lg.to_csv(os.path.join(DATA, "Open_Values_Log.csv"), index=False)
    print(lg.groupby("Rule").Tag_No.nunique().to_string())
    print(lg[lg.Field.isin(["Design_Pressure_Max_barg", "Range_Max_barg"])].to_string(index=False))


if __name__ == "__main__":
    main()
