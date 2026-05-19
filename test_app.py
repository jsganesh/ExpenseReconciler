import sys
import os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from backend.database import init_db, SessionLocal
from backend.models import BankStatement, Transaction, Bill, Match, ReconciliationRun
from backend.parsers.csv_parser import parse_csv_statement
from backend.matcher import reconcile, match_transaction_bill
from datetime import datetime

def test_csv_parser():
    print("=== Testing CSV Parser ===")
    with open("test_chase.csv") as f:
        txns = parse_csv_statement(f.read(), "Chase")
    print(f"Parsed {len(txns)} transactions")
    for t in txns[:3]:
        print(f"  {t['date'].strftime('%m/%d/%Y')} | {t['description']:<20} | ${t['amount']:.2f}")
    assert len(txns) == 10, f"Expected 10, got {len(txns)}"
    print("CSV Parser: PASS\n")
    return txns

def test_matching_engine():
    print("=== Testing Matching Engine ===")
    
    trans = Transaction(
        date=datetime(2026, 1, 15),
        description="Amazon.com",
        amount=45.99,
    )
    
    bill = Bill(
        vendor="Amazon",
        bill_date=datetime(2026, 1, 15),
        amount=45.99,
        extracted_text="Amazon.com order receipt",
    )
    
    result = match_transaction_bill(trans, bill)
    print(f"Exact match test: {result['match_type']} (confidence: {result['confidence']:.1f}%)")
    assert result["match_type"] == "exact"
    
    trans2 = Transaction(
        date=datetime(2026, 1, 20),
        description="Whole Foods Mkt #1234",
        amount=87.32,
    )
    
    bill2 = Bill(
        vendor="Whole Foods",
        bill_date=datetime(2026, 1, 21),
        amount=87.32,
        extracted_text="Whole Foods Market receipt #456",
    )
    
    result2 = match_transaction_bill(trans2, bill2)
    print(f"Fuzzy date match test: {result2['match_type']} (confidence: {result2['confidence']:.1f}%)")
    assert result2["match_type"] in ["exact", "fuzzy"]
    
    trans3 = Transaction(
        date=datetime(2026, 1, 25),
        description="AMZN Mktp US",
        amount=34.50,
    )
    
    bill3 = Bill(
        vendor="Target",
        bill_date=datetime(2026, 1, 25),
        amount=34.50,
        extracted_text="Target store receipt",
    )
    
    result3 = match_transaction_bill(trans3, bill3)
    print(f"No match test (different vendors): {result3}")
    assert result3 is None
    
    print("Matching Engine: PASS\n")

def test_full_reconciliation():
    print("=== Testing Full Reconciliation ===")
    
    init_db()
    db = SessionLocal()
    
    with open("test_chase.csv") as f:
        txns_data = parse_csv_statement(f.read(), "Chase")
    
    statement = BankStatement(
        filename="test_chase.csv",
        bank_name="Chase",
        statement_month="2026-01",
    )
    db.add(statement)
    db.flush()
    
    for t in txns_data:
        transaction = Transaction(
            statement_id=statement.id,
            date=t["date"],
            description=t["description"],
            amount=t["amount"],
            category=t.get("category"),
        )
        db.add(transaction)
    
    bills_data = [
        Bill(filename="amazon.pdf", source_type="pdf", vendor="Amazon", bill_date=datetime(2026, 1, 15), amount=45.99, extracted_text="Amazon.com order receipt"),
        Bill(filename="starbucks.pdf", source_type="pdf", vendor="Starbucks", bill_date=datetime(2026, 1, 16), amount=5.67, extracted_text="Starbucks coffee receipt"),
        Bill(filename="netflix.pdf", source_type="pdf", vendor="Netflix", bill_date=datetime(2026, 1, 18), amount=15.99, extracted_text="Netflix monthly subscription"),
        Bill(filename="wholefoods.pdf", source_type="pdf", vendor="Whole Foods", bill_date=datetime(2026, 1, 21), amount=87.32, extracted_text="Whole Foods Market grocery receipt"),
        Bill(filename="shell.pdf", source_type="pdf", vendor="Shell", bill_date=datetime(2026, 1, 22), amount=52.00, extracted_text="Shell gas station receipt"),
        Bill(filename="target.pdf", source_type="pdf", vendor="Target", bill_date=datetime(2026, 1, 25), amount=34.50, extracted_text="Target store purchase receipt"),
        Bill(filename="verizon.pdf", source_type="pdf", vendor="Verizon", bill_date=datetime(2026, 1, 27), amount=85.00, extracted_text="Verizon wireless bill"),
        Bill(filename="apple.pdf", source_type="pdf", vendor="Apple Store", bill_date=datetime(2026, 1, 28), amount=129.00, extracted_text="Apple Store purchase receipt"),
    ]
    
    for b in bills_data:
        db.add(b)
    
    db.commit()
    
    result = reconcile(db, "2026-01")
    
    print(f"Total transactions: {result['total_transactions']}")
    print(f"Total bills: {result['total_bills']}")
    print(f"Matched: {result['matched_count']}")
    print(f"Unmatched transactions: {len(result['unmatched_transactions'])}")
    print(f"Unmatched bills: {len(result['unmatched_bills'])}")
    print(f"Discrepancy: ${result['discrepancy']:.2f}")
    
    print("\nMatches:")
    for m in result["matches"]:
        print(f"  {m['transaction'].description:<25} <-> {m['bill'].vendor:<15} | {m['match'].match_type} ({m['match'].confidence:.0f}%)")
    
    print("\nUnmatched transactions:")
    for t in result["unmatched_transactions"]:
        print(f"  {t.description:<25} | ${t.amount:.2f}")
    
    print("\nUnmatched bills:")
    for b in result["unmatched_bills"]:
        print(f"  {b.vendor:<25} | ${b.amount:.2f}")
    
    assert result["matched_count"] >= 6, f"Expected at least 6 matches, got {result['matched_count']}"
    
    db.close()
    print("\nFull Reconciliation: PASS\n")

if __name__ == "__main__":
    try:
        test_csv_parser()
        test_matching_engine()
        test_full_reconciliation()
        print("=" * 50)
        print("ALL TESTS PASSED")
        print("=" * 50)
    except AssertionError as e:
        print(f"TEST FAILED: {e}")
        sys.exit(1)
    except Exception as e:
        print(f"ERROR: {e}")
        import traceback
        traceback.print_exc()
        sys.exit(1)
