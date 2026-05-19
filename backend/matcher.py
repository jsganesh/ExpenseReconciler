from typing import List, Dict, Any, Optional, Tuple
from datetime import datetime, timedelta
from rapidfuzz import fuzz, process
from sqlalchemy.orm import Session
from .models import Transaction, Bill, Match


EXACT_AMOUNT_TOLERANCE = 0.01
FUZZY_AMOUNT_TOLERANCE = 5.00
DATE_TOLERANCE_DAYS = 7
FUZZY_DATE_TOLERANCE_DAYS = 14
TEXT_MATCH_THRESHOLD = 75


def normalize_text(text: str) -> str:
    if not text:
        return ""
    text = text.lower().strip()
    text = "".join(c for c in text if c.isalnum() or c.isspace())
    return " ".join(text.split())


def extract_keywords(text: str) -> List[str]:
    if not text:
        return []
    stop_words = {"the", "a", "an", "and", "or", "but", "inc", "llc", "corp", "co", "the", "for", "to", "of", "at", "by", "from"}
    words = normalize_text(text).split()
    return [w for w in words if w not in stop_words and len(w) > 2]


def match_transaction_bill(transaction: Transaction, bill: Bill) -> Optional[Dict[str, Any]]:
    amount_diff = abs(transaction.amount - (bill.amount or 0))
    date_diff = abs((transaction.date - (bill.bill_date or transaction.date)).days) if bill.bill_date else 999

    trans_text = normalize_text(transaction.description)
    bill_text = normalize_text(bill.vendor or bill.extracted_text or "")

    text_score = fuzz.token_set_ratio(trans_text, bill_text) if bill_text else 0

    trans_keywords = set(extract_keywords(transaction.description))
    bill_keywords = set(extract_keywords(bill.vendor or bill.extracted_text or ""))
    keyword_overlap = len(trans_keywords & bill_keywords) / max(len(trans_keywords | bill_keywords), 1) * 100 if trans_keywords or bill_keywords else 0

    is_exact_amount = amount_diff <= EXACT_AMOUNT_TOLERANCE
    is_fuzzy_amount = amount_diff <= FUZZY_AMOUNT_TOLERANCE
    is_exact_date = date_diff <= DATE_TOLERANCE_DAYS
    is_fuzzy_date = date_diff <= FUZZY_DATE_TOLERANCE_DAYS
    is_good_text = text_score >= TEXT_MATCH_THRESHOLD or keyword_overlap >= 50

    if is_exact_amount and is_exact_date and is_good_text:
        return {
            "match_type": "exact",
            "confidence": min(95 + (100 - text_score) * 0.1, 100),
            "amount_diff": amount_diff,
            "date_diff_days": date_diff,
            "notes": f"Exact match: amount diff ${amount_diff:.2f}, date diff {date_diff}d, text score {text_score:.0f}%",
        }

    if is_exact_amount and is_fuzzy_date and is_good_text:
        return {
            "match_type": "fuzzy",
            "confidence": 80 + (text_score - TEXT_MATCH_THRESHOLD) * 0.2,
            "amount_diff": amount_diff,
            "date_diff_days": date_diff,
            "notes": f"Fuzzy date: amount matches, date off by {date_diff}d",
        }

    if is_fuzzy_amount and is_exact_date and is_good_text:
        return {
            "match_type": "fuzzy",
            "confidence": 75 + (text_score - TEXT_MATCH_THRESHOLD) * 0.15,
            "amount_diff": amount_diff,
            "date_diff_days": date_diff,
            "notes": f"Fuzzy amount: ${amount_diff:.2f} diff, date matches",
        }

    if is_fuzzy_amount and is_fuzzy_date and is_good_text:
        return {
            "match_type": "fuzzy",
            "confidence": 60 + (text_score - TEXT_MATCH_THRESHOLD) * 0.1,
            "amount_diff": amount_diff,
            "date_diff_days": date_diff,
            "notes": f"Fuzzy: ${amount_diff:.2f} diff, {date_diff}d off, text score {text_score:.0f}%",
        }

    if is_exact_amount and text_score >= 90:
        return {
            "match_type": "amount_only",
            "confidence": 70,
            "amount_diff": amount_diff,
            "date_diff_days": date_diff,
            "notes": f"Amount exact, high text match ({text_score:.0f}%), date unclear",
        }

    return None


def reconcile(
    db: Session,
    statement_month: str,
) -> Dict[str, Any]:
    transactions = db.query(Transaction).filter(
        Transaction.matched == False
    ).all()

    bills = db.query(Bill).filter(
        Bill.matched == False
    ).all()

    matches = []
    matched_transaction_ids = set()
    matched_bill_ids = set()

    for trans in transactions:
        best_match = None
        best_score = 0
        best_bill = None

        for bill in bills:
            if bill.id in matched_bill_ids:
                continue

            result = match_transaction_bill(trans, bill)
            if result and result["confidence"] > best_score:
                best_score = result["confidence"]
                best_match = result
                best_bill = bill

        if best_match and best_bill:
            match = Match(
                transaction_id=trans.id,
                bill_id=best_bill.id,
                match_type=best_match["match_type"],
                confidence=best_match["confidence"],
                amount_diff=best_match["amount_diff"],
                date_diff_days=best_match["date_diff_days"],
                notes=best_match["notes"],
            )
            db.add(match)
            db.flush()

            trans.matched = True
            trans.match_id = match.id
            best_bill.matched = True
            best_bill.match_id = match.id

            matches.append({
                "transaction": trans,
                "bill": best_bill,
                "match": match,
            })

            matched_transaction_ids.add(trans.id)
            matched_bill_ids.add(best_bill.id)

    db.commit()

    unmatched_transactions = [t for t in transactions if t.id not in matched_transaction_ids]
    unmatched_bills = [b for b in bills if b.id not in matched_bill_ids]

    total_statement_amount = sum(t.amount for t in transactions)
    total_bill_amount = sum(b.amount or 0 for b in bills)
    matched_amount = sum(m["match"].amount_diff or 0 for m in matches)

    return {
        "matches": matches,
        "unmatched_transactions": unmatched_transactions,
        "unmatched_bills": unmatched_bills,
        "total_transactions": len(transactions),
        "total_bills": len(bills),
        "matched_count": len(matches),
        "total_statement_amount": total_statement_amount,
        "total_bill_amount": total_bill_amount,
        "discrepancy": abs(total_statement_amount - total_bill_amount),
    }
