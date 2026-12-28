"""Semantic layer: RDF knowledge graph generated one-way from SQLite, SPARQL queries.

Vocabulary: own namespace sdt:, each data property annotated with the CFIHOS property name it
corresponds to (skos:closeMatch, as literal name; CFIHOS IDs to be added from the RDL) and its unit.
"""
from rdflib import RDF, RDFS, XSD, Graph, Literal, Namespace
from rdflib.namespace import SKOS

SDT = Namespace("http://example.org/sdt#")
TAG = Namespace("http://example.org/sdt/tag/")
MOD = Namespace("http://example.org/sdt/model/")
BOM = Namespace("http://example.org/sdt/bom/")
PO = Namespace("http://example.org/sdt/po/")
LINE = Namespace("http://example.org/sdt/line/")
PID = Namespace("http://example.org/sdt/pid/")

# field -> (rdf property, CFIHOS property name, unit, datatype)
TAG_MAPPING = {
    "Instrument_Type": ("instrumentType", "instrument type", None, XSD.string),
    "Service": ("service", "service description", None, XSD.string),
    "Fluid": ("fluid", "process fluid", None, XSD.string),
    "Sour_Service": ("sourService", "sour service requirement", None, XSD.string),
    "Design_Pressure_Max_barg": ("designPressureMax", "design pressure maximum", "bar(g)", XSD.decimal),
    "Design_Temp_Max_C": ("designTemperatureMax", "design temperature maximum", "degC", XSD.decimal),
    "Operating_Pressure_Max_barg": ("operatingPressureMax", "operating pressure maximum", "bar(g)", XSD.decimal),
    "Range_Min_barg": ("calibratedRangeMin", "calibrated range lower value", "bar(g)", XSD.decimal),
    "Range_Max_barg": ("calibratedRangeMax", "calibrated range upper value", "bar(g)", XSD.decimal),
    "Accuracy": ("accuracy", "accuracy", "% of span", XSD.string),
    "Wetted_Material": ("wettedMaterial", "wetted parts material", None, XSD.string),
    "Process_Connection": ("processConnection", "process connection type and size", None, XSD.string),
    "Seal_Size_Rating_Face": ("sealConnection", "diaphragm seal connection size, rating and facing", None, XSD.string),
    "Has_Diaphragm_Seal": ("hasDiaphragmSeal", "diaphragm seal required", None, XSD.string),
    "Hazardous_Area_Zone": ("hazardousAreaZone", "hazardous area zone", None, XSD.integer),
    "Gas_Group": ("gasGroup", "gas group", None, XSD.string),
    "Temp_Class": ("temperatureClass", "temperature class", None, XSD.string),
    "Ex_Protection": ("explosionProtection", "explosion protection type", None, XSD.string),
    "SIL_Required": ("silRequired", "safety integrity level", None, XSD.integer),
}
MODEL_MAPPING = {
    "MWP_bar": ("maxWorkingPressure", "maximum working pressure", "bar(g)", XSD.decimal),
    "OPL_bar": ("overpressureLimit", "overpressure limit", "bar(g)", XSD.decimal),
    "LRL_bar": ("lowerRangeLimit", "lower range limit", "bar(g)", XSD.decimal),
    "URL_bar": ("upperRangeLimit", "upper range limit", "bar(g)", XSD.decimal),
    "Temp_Min_C": ("processTemperatureMin", "process temperature minimum", "degC", XSD.decimal),
    "Temp_Max_C": ("processTemperatureMax", "process temperature maximum", "degC", XSD.decimal),
    "Wetted_Material": ("wettedMaterial", "wetted parts material", None, XSD.string),
    "NACE_Compliant": ("naceCompliant", "NACE MR0175 / ISO 15156 compliance", None, XSD.string),
    "Process_Connection": ("processConnection", "process connection type and size", None, XSD.string),
    "Gas_Group": ("gasGroup", "gas group", None, XSD.string),
    "SIL_Capability": ("silCapability", "safety integrity level capability", None, XSD.integer),
    "Unit_Price_EUR": ("unitPrice", "unit price", "EUR", XSD.decimal),
}


def _lit(v, dt):
    if v is None or v == "" or (isinstance(v, float) and v != v):
        return None
    if dt == XSD.decimal:
        return Literal(float(v), datatype=XSD.decimal)
    if dt == XSD.integer:
        return Literal(int(float(v)), datatype=XSD.integer)
    return Literal(str(v))


def safe(s):
    return "".join(c if c.isalnum() or c in "-_" else "_" for c in str(s))


def build_graph(tags, catalogue, bom, tag_bom):
    """tags: DataFrame of the current revision; catalogue/bom/tag_bom: DataFrames. Returns rdflib Graph."""
    g = Graph()
    g.bind("sdt", SDT); g.bind("tag", TAG); g.bind("model", MOD); g.bind("bom", BOM); g.bind("po", PO)
    g.bind("line", LINE); g.bind("pid", PID); g.bind("skos", SKOS)
    for cls, label in [("PressureTransmitter", "pressure transmitter (tag)"), ("TransmitterModel", "catalogue model configuration"),
                       ("BOMLine", "bill of materials line"), ("PurchaseOrder", "purchase order"),
                       ("ProcessLine", "process line"), ("PID", "piping and instrumentation diagram")]:
        g.add((SDT[cls], RDF.type, RDFS.Class)); g.add((SDT[cls], RDFS.label, Literal(label)))
    for mapping in (TAG_MAPPING, MODEL_MAPPING):
        for _, (p, cf, unit, _dt) in mapping.items():
            g.add((SDT[p], RDF.type, RDF.Property))
            g.add((SDT[p], SKOS.closeMatch, Literal(f"CFIHOS: {cf}")))
            if unit:
                g.add((SDT[p], SDT.unit, Literal(unit)))

    for _, m in catalogue.iterrows():
        u = MOD[safe(m.Model_ID)]
        g.add((u, RDF.type, SDT.TransmitterModel)); g.add((u, RDFS.label, Literal(m.Model_ID)))
        for f, (p, _, _, dt) in MODEL_MAPPING.items():
            lit = _lit(m.get(f), dt)
            if lit is not None:
                g.add((u, SDT[p], lit))
    pos = set()
    for _, b in bom.iterrows():
        u = BOM[safe(b.BOM_Line)]
        g.add((u, RDF.type, SDT.BOMLine)); g.add((u, RDFS.label, Literal(b.BOM_Line)))
        g.add((u, SDT.forModel, MOD[safe(b.Model_ID)]))
        g.add((u, SDT.quantity, Literal(int(b.Quantity), datatype=XSD.integer)))
        g.add((u, SDT.unitPrice, Literal(float(b.Unit_Price_EUR), datatype=XSD.decimal)))
        g.add((u, SDT.procurementStatus, Literal(b.Status)))
        if b.PO_No:
            g.add((u, SDT.orderedOn, PO[safe(b.PO_No)])); g.add((u, SDT.poLine, Literal(b.PO_Line)))
            pos.add(b.PO_No)
    for p in pos:
        g.add((PO[safe(p)], RDF.type, SDT.PurchaseOrder)); g.add((PO[safe(p)], RDFS.label, Literal(p)))
    t2b = dict(zip(tag_bom.Tag_No, tag_bom.BOM_Line))
    for _, t in tags.iterrows():
        u = TAG[safe(t.Tag_No)]
        g.add((u, RDF.type, SDT.PressureTransmitter)); g.add((u, RDFS.label, Literal(t.Tag_No)))
        for f, (p, _, _, dt) in TAG_MAPPING.items():
            lit = _lit(t.get(f), dt)
            if lit is not None:
                g.add((u, SDT[p], lit))
        if t.get("Selected_Model"):
            g.add((u, SDT.hasSelectedModel, MOD[safe(t.Selected_Model)]))
        if t.Tag_No in t2b:
            g.add((u, SDT.procuredIn, BOM[safe(t2b[t.Tag_No])]))
        if t.get("Process_Line"):
            g.add((u, SDT.installedOn, LINE[safe(t.Process_Line)]))
            g.add((LINE[safe(t.Process_Line)], RDF.type, SDT.ProcessLine)); g.add((LINE[safe(t.Process_Line)], RDFS.label, Literal(t.Process_Line)))
        if t.get("PID_No"):
            g.add((u, SDT.shownOn, PID[safe(t.PID_No)]))
            g.add((PID[safe(t.PID_No)], RDF.type, SDT.PID)); g.add((PID[safe(t.PID_No)], RDFS.label, Literal(t.PID_No)))
    return g


# --------------------------------------------------------------------------- SPARQL
Q_TRACE = """
PREFIX sdt: <http://example.org/sdt#>
PREFIX rdfs: <http://www.w3.org/2000/01/rdf-schema#>
SELECT ?tag ?model ?bom ?po ?poLine ?status ?price WHERE {
  VALUES ?tagLabel { %s }
  ?t rdfs:label ?tagLabel ; sdt:procuredIn ?b .
  BIND(STR(?tagLabel) AS ?tag)
  ?b rdfs:label ?bom ; sdt:forModel ?m ; sdt:procurementStatus ?status ; sdt:unitPrice ?price .
  ?m rdfs:label ?model .
  OPTIONAL { ?b sdt:orderedOn ?p . ?p rdfs:label ?po . ?b sdt:poLine ?poLine . }
}"""

Q_TAG_MODEL = """
PREFIX sdt: <http://example.org/sdt#>
PREFIX rdfs: <http://www.w3.org/2000/01/rdf-schema#>
SELECT ?tag ?model ?dp ?mwp ?url ?tmax WHERE {
  ?t a sdt:PressureTransmitter ; rdfs:label ?tag ; sdt:hasSelectedModel ?m .
  ?m rdfs:label ?model ; sdt:maxWorkingPressure ?mwp ; sdt:upperRangeLimit ?url ; sdt:processTemperatureMax ?tmax .
  OPTIONAL { ?t sdt:designPressureMax ?dp }
}"""

Q_SAME_LINE = """
PREFIX sdt: <http://example.org/sdt#>
PREFIX rdfs: <http://www.w3.org/2000/01/rdf-schema#>
SELECT ?line (COUNT(?t) AS ?tags) (GROUP_CONCAT(?tag; separator=", ") AS ?tagList) WHERE {
  ?t sdt:installedOn ?l ; rdfs:label ?tag . ?l rdfs:label ?line .
} GROUP BY ?line HAVING (COUNT(?t) > 1) ORDER BY DESC(?tags)"""

Q_EXPOSURE_BY_STATUS = """
PREFIX sdt: <http://example.org/sdt#>
SELECT ?status (SUM(?q * ?price) AS ?value) (COUNT(?b) AS ?lines) WHERE {
  ?b a sdt:BOMLine ; sdt:procurementStatus ?status ; sdt:quantity ?q ; sdt:unitPrice ?price .
} GROUP BY ?status"""


def trace(g, tags):
    """tag -> model -> BOM line -> PO with status and price (SPARQL)"""
    if not tags:
        return []
    values = " ".join(f'"{t}"' for t in tags)
    return [{k: (str(r[k]) if r[k] is not None else "") for k in ("tag", "model", "bom", "po", "poLine", "status", "price")}
            for r in g.query(Q_TRACE % values)]
