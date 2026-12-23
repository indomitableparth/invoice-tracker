import io, re
import pandas as pd
import pypdfium2 as pdfium
import pytesseract
import streamlit as st
from PIL import Image, ImageDraw, ImageFont, ImageOps

st.set_page_config(page_title="Invoice Checker", page_icon="🧾", layout="wide")
orders = pd.read_csv("sales_orders.csv")

SAMPLES = {
    "Correct invoice": ("INV-101", "SO-1001", [("Acetone Drum", 10, 4500), ("Safety Gloves", 50, 120)]),
    "Wrong price": ("INV-102", "SO-1002", [("Sodium Sulphate", 20, 950)]),
    "Unknown order": ("INV-103", "SO-9999", [("Filter Cartridge", 5, 700)]),
}

def sample_image(name):
    inv, so, items = SAMPLES[name]
    lines = ["TAX INVOICE", "Vendor: Demo Supplies Pvt Ltd", f"Invoice No: {inv}",
             f"Sales Order: {so}", "Date: 15-12-2026", "", "Item   Qty   Rate   Amount"]
    lines += [f"{i}   {q}   {p:.2f}   {q*p:.2f}" for i, q, p in items]
    lines += ["", f"Total: {sum(q*p for _, q, p in items):.2f}"]
    img = Image.new("RGB", (1000, 120 + 60 * len(lines)), "white")
    d, font = ImageDraw.Draw(img), ImageFont.load_default(size=32)
    for n, line in enumerate(lines):
        d.text((60, 60 + 60 * n), line, fill="black", font=font)
    return img

def ocr(pages):
    return "\n".join(pytesseract.image_to_string(ImageOps.grayscale(p), config="--psm 6") for p in pages)

def num(s):
    return float(s.replace(",", ""))

def extract_fields(text):
    def find(pattern):
        m = re.search(pattern, text, re.I | re.M)
        return m.group(1).strip() if m else ""
    rows = re.findall(r"^(.+?)\s+(\d+)\s+([\d,]+\.\d{2})\s+([\d,]+\.\d{2})\s*$", text, re.M)
    total = find(r"^\s*Total\s*:?\s*([\d,]+\.\d{2})")
    return {
        "invoice_no": find(r"Invoice\s*No\.?\s*:?\s*([A-Z0-9\-/]+)"),
        "order_no": find(r"Sales\s*Order\s*:?\s*([A-Z0-9\-/]+)").upper(),
        "vendor": find(r"Vendor\s*:\s*(.+)"),
        "total": num(total) if total else None,
        "items": [(i.strip(), int(q), num(p), num(a)) for i, q, p, a in rows],
    }

def check(d):
    issues = []
    so = orders[orders.order_no == d["order_no"]]
    if not d["invoice_no"]:
        issues.append("Invoice number not found")
    if so.empty:
        issues.append(f"Sales order '{d['order_no'] or 'missing'}' is not on the list")
    if not d["items"]:
        issues.append("No line items could be read")
    seen = set()
    for item, qty, price, amount in d["items"]:
        row = so[so["item"].str.lower() == item.lower()]
        seen.add(item.lower())
        if abs(qty * price - amount) > 0.01:
            issues.append(f"{item}: quantity × rate does not equal amount")
        if so.empty:
            continue
        if row.empty:
            issues.append(f"{item}: not part of this order")
            continue
        r = row.iloc[0]
        if qty != r.qty:
            issues.append(f"{item}: quantity {qty}, ordered {r.qty}")
        if abs(price - r.price) > 0.01:
            issues.append(f"{item}: rate {price:.2f}, agreed {r.price:.2f}")
    issues += [f"{i}: missing from invoice" for i in so["item"] if i.lower() not in seen]
    if d["total"] is None or abs(d["total"] - sum(i[3] for i in d["items"])) > 0.01:
        issues.append("Total is missing or does not match the line items")
    return issues

st.title("Invoice vs sales order checker")
st.write("Upload an invoice or try a sample. Demo only, so please don't upload real invoices.")

history = st.session_state.setdefault("history", {})
left, right = st.columns(2)
with left:
    choice = st.selectbox("Sample invoice", list(SAMPLES))
    upload = st.file_uploader("Or upload your own", type=["png", "jpg", "jpeg", "pdf"])
    pages = None
    try:
        if upload and upload.name.lower().endswith(".pdf"):
            pdf = pdfium.PdfDocument(upload.getvalue())
            pages = [pdf[i].render(scale=3).to_pil() for i in range(min(len(pdf), 3))]
        elif upload:
            pages = [ImageOps.exif_transpose(Image.open(upload)).convert("RGB")]
        else:
            pages = [sample_image(choice)]
        st.image(pages[0])
    except Exception:
        st.error("This file could not be opened. Try another PDF or image.")
    run = st.button("Check invoice", type="primary", disabled=pages is None)

with right:
    if run:
        text = ocr(pages)
        d = extract_fields(text)
        issues = check(d)
        status = "Needs review" if issues else "Approved"
        (st.error if issues else st.success)(status)
        for i in issues:
            st.write("- " + i)
        st.write(f"**Invoice:** {d['invoice_no']}  \n**Order:** {d['order_no']}  \n**Vendor:** {d['vendor']}")
        st.dataframe(pd.DataFrame(d["items"], columns=["Item", "Qty", "Rate", "Amount"]), hide_index=True)
        with st.expander("Text read by OCR"):
            st.text(text)
        key = d["invoice_no"] or f"unread-{len(history)}"
        history[key] = {"Invoice": d["invoice_no"], "Order": d["order_no"], "Total": d["total"],
                        "Status": status, "Reasons": "; ".join(issues)}

if history:
    st.subheader("Checked in this session")
    df = pd.DataFrame(history.values())
    a, b = st.columns(2)
    a.metric("Approved", int((df.Status == "Approved").sum()))
    b.metric("Needs review", int((df.Status == "Needs review").sum()))
    st.dataframe(df, hide_index=True)
    buf = io.BytesIO()
    df.to_excel(buf, index=False)
    st.download_button("Download Excel", buf.getvalue(), "invoice_results.xlsx")

with st.expander("Sales orders used for matching"):
    st.dataframe(orders, hide_index=True)
