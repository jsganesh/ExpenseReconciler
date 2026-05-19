import re
import io
from datetime import datetime
from typing import Dict, Any, Optional
from PIL import Image
import pytesseract
import pdfplumber


COMMON_DATE_FORMATS = [
    r"\d{2}/\d{2}/\d{4}", r"\d{2}-\d{2}-\d{4}", r"\d{4}-\d{2}-\d{2}",
    r"\d{2}/\d{2}/\d{2}", r"[A-Z][a-z]{2}\s+\d{1,2},?\s+\d{4}",
    r"\d{1,2}\s+[A-Z][a-z]{2}\s+\d{4}",
]

AMOUNT_PATTERNS = [
    r"\$\s*[\d,]+\.\d{2}", r"[\d,]+\.\d{2}\s*USD", r"Total[:\s]*\$\s*([\d,]+\.\d{2})",
    r"Amount[:\s]*\$\s*([\d,]+\.\d{2})", r"Balance[:\s]*\$\s*([\d,]+\.\d{2})",
    r"Grand\s*Total[:\s]*\$\s*([\d,]+\.\d{2})", r"Amount\s+Paid[:\s]*\$\s*([\d,]+\.\d{2})",
]


def parse_amount_from_text(text: str) -> Optional[float]:
    for pattern in AMOUNT_PATTERNS:
        match = re.search(pattern, text, re.IGNORECASE)
        if match:
            amount_str = match.group(1) if match.lastindex else match.group(0)
            amount_str = amount_str.replace("$", "").replace(",", "").strip()
            try:
                return float(amount_str)
            except ValueError:
                continue

    dollar_matches = re.findall(r"\$[\d,]+\.\d{2}", text)
    if dollar_matches:
        amounts = []
        for m in dollar_matches:
            try:
                amounts.append(float(m.replace("$", "").replace(",", "")))
            except ValueError:
                pass
        if amounts:
            return max(amounts)

    return None


def parse_date_from_text(text: str) -> Optional[datetime]:
    for pattern in COMMON_DATE_FORMATS:
        match = re.search(pattern, text)
        if match:
            date_str = match.group(0)
            for fmt in ["%m/%d/%Y", "%m-%d-%Y", "%Y-%m-%d", "%d/%m/%Y", "%m/%d/%y", "%b %d, %Y", "%B %d, %Y", "%d %b %Y"]:
                try:
                    return datetime.strptime(date_str, fmt)
                except ValueError:
                    continue
    return None


def parse_vendor_from_text(text: str) -> Optional[str]:
    lines = text.strip().split("\n")
    for line in lines[:10]:
        line = line.strip()
        if len(line) > 3 and not any(x in line.lower() for x in ["invoice", "receipt", "order", "total", "date", "amount"]):
            if re.search(r"[A-Z][a-z]+", line):
                return line[:100]
    return None


def parse_pdf_bill(file_content: bytes) -> Dict[str, Any]:
    text = ""
    with pdfplumber.open(io.BytesIO(file_content)) as pdf:
        for page in pdf.pages:
            page_text = page.extract_text()
            if page_text:
                text += page_text + "\n"

    return {
        "extracted_text": text,
        "amount": parse_amount_from_text(text),
        "bill_date": parse_date_from_text(text),
        "vendor": parse_vendor_from_text(text),
    }


def parse_image_bill(file_content: bytes) -> Dict[str, Any]:
    image = Image.open(io.BytesIO(file_content))
    text = pytesseract.image_to_string(image)

    return {
        "extracted_text": text,
        "amount": parse_amount_from_text(text),
        "bill_date": parse_date_from_text(text),
        "vendor": parse_vendor_from_text(text),
    }


def parse_email_bill(file_content: bytes) -> Dict[str, Any]:
    text = file_content.decode("utf-8", errors="ignore")

    return {
        "extracted_text": text,
        "amount": parse_amount_from_text(text),
        "bill_date": parse_date_from_text(text),
        "vendor": parse_vendor_from_text(text),
    }


def parse_bill(file_content: bytes, source_type: str) -> Dict[str, Any]:
    if source_type == "pdf":
        return parse_pdf_bill(file_content)
    elif source_type in ["image", "scan", "screenshot"]:
        return parse_image_bill(file_content)
    elif source_type == "email":
        return parse_email_bill(file_content)
    else:
        return parse_pdf_bill(file_content)
