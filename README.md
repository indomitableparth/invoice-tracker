# Invoice vs sales order checker
Reads an invoice (image or PDF) with OCR, matches it to a sales order, and marks it Approved or Needs review.

Stack: Python, Streamlit, Tesseract, pandas.

## Run locally
Install Tesseract, then: `pip install -r requirements.txt` and `streamlit run app.py`

## Limits
Field extraction is rule-based and expects the sample layout. Demo data only.
