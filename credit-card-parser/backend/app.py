import io
import re
import pdfplumber
import pytesseract
from pdf2image import convert_from_bytes
from flask import Flask, request, jsonify
from flask_cors import CORS

app = Flask(__name__)
CORS(app)

# -----------------------------------------------------------
# Regex patterns for different credit card statement formats
# -----------------------------------------------------------
BANK_PATTERNS = {
    "hdfc": {
        "issuer": "HDFC Bank",
        "card_number": r"Card Number\s*:\s*XXXX XXXX XXXX (\d{4})",
        "due_date": r"Payment Due Date\s*:\s*(\d{2}/\d{2}/\d{4})",
        "total_due": r"Total Amount Due\s*[|:\s]*([\d,]+\.\d{2})",
        "statement_period": r"Statement Period\s*:\s*(\d{2}/\d{2}/\d{4} to \d{2}/\d{2}/\d{4})",
    },
    "icici": {
        "issuer": "ICICI Bank",
        "card_number": r"Card No\.\s*:\s*XXXX XXXX XXXX (\d{4})",
        "due_date": r"Due Date\s*:\s*(\d{2}-\w{3}-\d{4})",
        "total_due": r"Total Amount Due\s*[:\s]*([\d,]+\.\d{2})",
        "statement_period": r"Statement Date\s*:\s*(\d{2}-\w{3}-\d{4})",
    },
    "sbi": {
        "issuer": "SBI Card",
        "card_number": r"CARD NO\.\s*:\s*XXXX XXXX XXXX (\d{4})",
        "due_date": r"Payment Due Date\s*(\d{2} \w{3} \d{2})",
        "total_due": r"Total Amount Due\s*Cr\s*([\d,]+\.\d{2})",
        "statement_period": r"Statement Date\s*(\d{2} \w{3} \d{2})",
    },
    "axis": {
        "issuer": "Axis Bank",
        "card_number": r"Card Number\s*XXXX XXXX XXXX (\d{4})",
        "due_date": r"Payment Due Date\s*:\s*(\d{2}-\w{3}-\d{4})",
        "total_due": r"Total Amount Due\s*[:\s]*Rs\.\s*([\d,]+\.\d{2})",
        "statement_period": r"Statement Date\s*:\s*(\d{2}-\w{3}-\d{4})",
    },
    "amex": {
        "issuer": "American Express",
        "card_number": r"Cardmember\s*:.*\s*(\d{5})",
        "due_date": r"Please Pay By\s*:\s*(\w+\s\d{1,2},\s\d{4})",
        "total_due": r"New Balance\s*[:\s]*\$?([\d,]+\.\d{2})",
        "statement_period": r"Statement date\s*:\s*(\w+\s\d{1,2},\s\d{4})",
    },
}


# -----------------------------------------------------------
# PDF text extraction utilities
# -----------------------------------------------------------
def extract_text_with_plumber(pdf_file):
    """Extract text using pdfplumber for text-based PDFs."""
    try:
        with pdfplumber.open(pdf_file) as pdf:
            text = "\n".join(page.extract_text() or "" for page in pdf.pages)
            return text.strip()
    except Exception as e:
        print(f"[ERROR] pdfplumber extraction failed: {e}")
        return ""


def extract_text_with_ocr(pdf_bytes):
    """Extract text from image-based PDFs using OCR."""
    try:
        pages = convert_from_bytes(pdf_bytes)
        text = "\n".join(pytesseract.image_to_string(page) for page in pages)
        return text.strip()
    except Exception as e:
        print(f"[ERROR] OCR extraction failed: {e}")
        return ""


# -----------------------------------------------------------
# Core logic: detect issuer and parse statement fields
# -----------------------------------------------------------
def parse_statement(text):
    detected_bank = next(
        (bank for bank, data in BANK_PATTERNS.items() if re.search(data["issuer"], text, re.I)),
        None,
    )

    if not detected_bank:
        return {"error": "Could not determine the credit card issuer. This bank is not supported."}

    patterns = BANK_PATTERNS[detected_bank]
    extracted = {"issuer": patterns["issuer"]}

    for field, pattern in patterns.items():
        if field == "issuer":
            continue
        match = re.search(pattern, text, re.I)
        extracted[field] = match.group(1).strip() if match else "Not Found"

    return extracted


# -----------------------------------------------------------
# Flask route: handle PDF uploads and return parsed data
# -----------------------------------------------------------
@app.route("/parse", methods=["POST"])
def parse_pdf():
    if "file" not in request.files:
        return jsonify({"error": "No file provided"}), 400

    pdf_file = request.files["file"]
    if not pdf_file.filename.lower().endswith(".pdf"):
        return jsonify({"error": "Invalid file type. Please upload a PDF."}), 400

    try:
        pdf_bytes = pdf_file.read()
        pdf_stream = io.BytesIO(pdf_bytes)

        text = extract_text_with_plumber(pdf_stream) or extract_text_with_ocr(pdf_bytes)
        if not text:
            return jsonify({"error": "Unable to extract text. PDF might be corrupted."}), 500

        result = parse_statement(text)
        return jsonify(result)

    except Exception as e:
        print(f"[ERROR] Unexpected issue: {e}")
        return jsonify({"error": f"Internal server error: {e}"}), 500


# -----------------------------------------------------------
# Main entry
# -----------------------------------------------------------
if __name__ == "__main__":
    app.run(debug=True, port=5000)
