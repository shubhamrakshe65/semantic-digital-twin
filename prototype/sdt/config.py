"""Paths and settings used by all scripts."""
import os

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
DATA = os.path.join(ROOT, "data")
SCEN = os.path.join(DATA, "scenarios")
RESULTS = os.path.join(ROOT, "results")
DB = os.path.join(DATA, "twin.db")

INDEX_REV01 = os.path.join(DATA, "Instrument_Index_Rev01.csv")
CATALOGUE = os.path.join(DATA, "Transmitter_Catalogue.csv")
PROC_XLSX = os.path.join(DATA, "Procurement_BOM_PO.xlsx")
BOM_CSV = os.path.join(DATA, "Procurement_BOM.csv")          # one row per BOM / PO line
TAG_BOM_CSV = os.path.join(DATA, "Procurement_Tag_BOM.csv")  # tag -> BOM line

SEED = 20260412

# status factors (assumptions, thesis Table "Procurement Status Factors")
STATUS_FACTORS = {"Not ordered": 0.0, "PO released": 0.15, "In manufacturing": 0.60, "Delivered": 1.00}
STATUS_ORDER = list(STATUS_FACTORS)

# fields that carry engineering meaning (compared after unit normalisation) - everything else is descriptive
ENGINEERING_FIELDS = [
    "Instrument_Type", "Sour_Service", "Operating_Pressure_Max_barg", "Operating_Temp_Max_C",
    "Design_Pressure_Max_barg", "Design_Pressure_Min_barg", "Design_Temp_Max_C",
    "Range_Min_barg", "Range_Max_barg", "Accuracy", "Output_Signal", "Element_Material", "Wetted_Material",
    "Fill_Fluid", "Process_Connection", "Hazardous_Area_Zone", "Gas_Group", "Temp_Class", "Ex_Protection",
    "Enclosure", "SIL_Required", "Has_Diaphragm_Seal", "Seal_Size_Rating_Face", "Diaphragm_Material",
    "Capillary_Length_m", "Manifold", "Process_Line", "PID_No",
]
DESCRIPTIVE_FIELDS = ["Service", "Vessel_No", "Line_Size", "Line_Material", "Fluid", "Fluid_State", "Special_Conditions",
                      "Electrical_Connection", "Housing_Material", "O_Ring_Material", "Element_Type"]
NUMERIC_FIELDS = {"Operating_Pressure_Max_barg", "Operating_Temp_Max_C", "Design_Pressure_Max_barg",
                  "Design_Pressure_Min_barg", "Design_Temp_Max_C", "Range_Min_barg", "Range_Max_barg",
                  "Capillary_Length_m", "Hazardous_Area_Zone", "SIL_Required"}
REL_TOL = 1e-4   # relative tolerance for numeric comparison (rounding after unit conversion)
