import csv
import io
import re
from datetime import datetime
from typing import List, Dict, Any


COMMON_DATE_FORMATS = [
    "%m/%d/%Y", "%m-%d-%Y", "%Y-%m-%d", "%d/%m/%Y", "%d-%m-%Y",
    "%m/%d/%y", "%m-%d-%y", "%Y/%m/%d", "%b %d, %Y", "%B %d, %Y",
    "%d %b %Y", "%d %B %Y",
]


def parse_date(date_str: str) -> datetime:
    date_str = date_str.strip()
    for fmt in COMMON_DATE_FORMATS:
        try:
            return datetime.strptime(date_str, fmt)
        except ValueError:
            continue
    raise ValueError(f"Unable to parse date: {date_str}")


def parse_amount(amount_str: str) -> float:
    amount_str = amount_str.strip().replace("$", "").replace(",", "")
    if amount_str.startswith("(") and amount_str.endswith(")"):
        amount_str = "-" + amount_str[1:-1]
    return float(amount_str)


def detect_columns(headers: List[str]) -> Dict[str, int]:
    col_map = {}
    for i, h in enumerate(headers):
        h_lower = h.lower().strip()
        if any(x in h_lower for x in ["date", "trans date", "posted"]):
            col_map["date"] = i
        elif any(x in h_lower for x in ["description", "merchant", "details", "narrative"]):
            col_map["description"] = i
        elif any(x in h_lower for x in ["amount", "debit"]):
            col_map["amount"] = i
        elif any(x in h_lower for x in ["credit"]):
            col_map["credit"] = i
        elif any(x in h_lower for x in ["category", "type"]):
            col_map["category"] = i
    return col_map


def parse_csv_statement(file_content: str, bank_name: str) -> List[Dict[str, Any]]:
    reader = csv.reader(io.StringIO(file_content))
    rows = list(reader)

    if not rows:
        return []

    headers = rows[0]
    col_map = detect_columns(headers)

    if "date" not in col_map or "description" not in col_map:
        raise ValueError("CSV must contain date and description columns")

    transactions = []
    for row in rows[1:]:
        if not row or all(cell.strip() == "" for cell in row):
            continue

        try:
            date = parse_date(row[col_map["date"]])
            description = row[col_map["description"]].strip()

            if "credit" in col_map and col_map["credit"] < len(row) and row[col_map["credit"]].strip():
                amount = parse_amount(row[col_map["credit"]])
            elif "amount" in col_map and col_map["amount"] < len(row):
                amount = parse_amount(row[col_map["amount"]])
            else:
                continue

            category = None
            if "category" in col_map and col_map["category"] < len(row):
                category = row[col_map["category"]].strip() or None

            transactions.append({
                "date": date,
                "description": description,
                "amount": amount,
                "category": category,
            })
        except (ValueError, IndexError):
            continue

    return transactions
