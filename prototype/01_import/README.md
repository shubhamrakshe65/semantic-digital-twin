# Step 1: import the datasheets into an anonymised instrument index

The source datasheets are confidential and not part of the repository. With access to them, the index is rebuilt with:

    swift prototype/01_import/extract_pdf_text.swift <datasheets.pdf> data/private_CONFIDENTIAL/datasheets_text.txt
    python3 prototype/01_import/parse_datasheets.py data/private_CONFIDENTIAL/datasheets_text.txt data data/private_CONFIDENTIAL
    .venv/bin/python prototype/01_import/fill_open_values.py

Output
- `data/Instrument_Index_Rev01_parsed.xlsx / .csv`: anonymised index, values still open in the source flagged
  (sheets Instrument_Index, Data_Dictionary, Validation)
- `data/Instrument_Index_Rev01.csv`: complete Revision 01 after the fill rules F1 to F4
- `data/Open_Values_Log.csv`: every value filled by the rules F1 to F4, with its rule and basis (F5 to F8: sheet `Open_Values_Log` of `data/Datasheets_Rev01_Complete.xlsx`)
- `data/private_CONFIDENTIAL/`: raw text and tag mapping; confidential, excluded by `.gitignore`

`extract_pdf_text.swift` needs macOS (PDFKit); `parse_datasheets.py` needs only the Python standard library.
`make_appendix_dictionary.py` writes the data dictionary of thesis Appendix A.
