from fastapi import APIRouter, Depends, UploadFile, File, Form, HTTPException, Request
from fastapi.responses import HTMLResponse
from sqlalchemy.orm import Session
from datetime import datetime
from typing import List
import os
import shutil

from ..database import get_db, init_db
from ..models import BankStatement, Transaction, Bill, Match, ReconciliationRun
from ..parsers import parse_csv_statement, parse_bill
from ..matcher import reconcile

router = APIRouter()

BASE_DIR = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
UPLOAD_DIR = os.path.join(BASE_DIR, "uploads")


@router.get("/", response_class=HTMLResponse)
async def index(request: Request, db: Session = Depends(get_db)):
    runs = db.query(ReconciliationRun).order_by(ReconciliationRun.run_date.desc()).limit(10).all()
    return {"request": request, "runs": runs}


@router.post("/upload/statement")
async def upload_statement(
    file: UploadFile = File(...),
    bank_name: str = Form(...),
    statement_month: str = Form(...),
    db: Session = Depends(get_db),
):
    if not file.filename.endswith(".csv"):
        raise HTTPException(status_code=400, detail="Only CSV files accepted for statements")

    content = await file.read()
    content_str = content.decode("utf-8")

    save_path = os.path.join(UPLOAD_DIR, "statements", f"{datetime.utcnow().strftime('%Y%m%d_%H%M%S')}_{file.filename}")
    os.makedirs(os.path.dirname(save_path), exist_ok=True)
    with open(save_path, "wb") as f:
        f.write(content)

    transactions_data = parse_csv_statement(content_str, bank_name)

    statement = BankStatement(
        filename=file.filename,
        bank_name=bank_name,
        statement_month=statement_month,
    )
    db.add(statement)
    db.flush()

    for t in transactions_data:
        transaction = Transaction(
            statement_id=statement.id,
            date=t["date"],
            description=t["description"],
            amount=t["amount"],
            category=t.get("category"),
        )
        db.add(transaction)

    db.commit()

    return {
        "message": f"Uploaded {len(transactions_data)} transactions from {bank_name}",
        "transaction_count": len(transactions_data),
        "statement_id": statement.id,
    }


@router.post("/upload/bills/bulk")
async def upload_bills_bulk(
    files: List[UploadFile] = File(...),
    source_type: str = Form(...),
    db: Session = Depends(get_db),
):
    results = []
    for file in files:
        try:
            content = await file.read()
            save_path = os.path.join(UPLOAD_DIR, "bills", f"{datetime.utcnow().strftime('%Y%m%d_%H%M%S')}_{file.filename}")
            os.makedirs(os.path.dirname(save_path), exist_ok=True)
            with open(save_path, "wb") as f:
                f.write(content)

            parsed = parse_bill(content, source_type)

            bill = Bill(
                filename=file.filename,
                source_type=source_type,
                vendor=parsed.get("vendor"),
                bill_date=parsed.get("bill_date"),
                amount=parsed.get("amount"),
                extracted_text=parsed.get("extracted_text", "")[:5000],
            )
            db.add(bill)
            results.append({"filename": file.filename, "status": "success", "vendor": parsed.get("vendor"), "amount": parsed.get("amount")})
        except Exception as e:
            results.append({"filename": file.filename, "status": "error", "error": str(e)})

    db.commit()

    return {"uploaded": len([r for r in results if r["status"] == "success"]), "results": results}


@router.post("/upload/bill")
async def upload_bill(
    file: UploadFile = File(...),
    source_type: str = Form(...),
    db: Session = Depends(get_db),
):
    allowed_types = ["pdf", "image", "scan", "screenshot", "email"]
    if source_type not in allowed_types:
        raise HTTPException(status_code=400, detail=f"Source type must be one of: {', '.join(allowed_types)}")

    content = await file.read()

    save_path = os.path.join(UPLOAD_DIR, "bills", f"{datetime.utcnow().strftime('%Y%m%d_%H%M%S')}_{file.filename}")
    os.makedirs(os.path.dirname(save_path), exist_ok=True)
    with open(save_path, "wb") as f:
        f.write(content)

    parsed = parse_bill(content, source_type)

    bill = Bill(
        filename=file.filename,
        source_type=source_type,
        vendor=parsed.get("vendor"),
        bill_date=parsed.get("bill_date"),
        amount=parsed.get("amount"),
        extracted_text=parsed.get("extracted_text", "")[:5000],
    )
    db.add(bill)
    db.commit()

    return {
        "message": f"Bill uploaded: {file.filename}",
        "vendor": parsed.get("vendor"),
        "amount": parsed.get("amount"),
        "bill_date": parsed.get("bill_date"),
        "bill_id": bill.id,
    }


@router.post("/reconcile")
async def run_reconciliation(
    statement_month: str = Form(...),
    db: Session = Depends(get_db),
):
    result = reconcile(db, statement_month)

    run = ReconciliationRun(
        statement_month=statement_month,
        total_transactions=result["total_transactions"],
        total_bills=result["total_bills"],
        matched_count=result["matched_count"],
        unmatched_transactions=len(result["unmatched_transactions"]),
        unmatched_bills=len(result["unmatched_bills"]),
        total_statement_amount=result["total_statement_amount"],
        total_bill_amount=result["total_bill_amount"],
        discrepancy=result["discrepancy"],
    )
    db.add(run)
    db.commit()

    return {
        "run_id": run.id,
        "matched": result["matched_count"],
        "unmatched_transactions": len(result["unmatched_transactions"]),
        "unmatched_bills": len(result["unmatched_bills"]),
        "discrepancy": result["discrepancy"],
        "matches": [
            {
                "transaction_desc": m["transaction"].description,
                "transaction_amount": m["transaction"].amount,
                "bill_vendor": m["bill"].vendor,
                "bill_amount": m["bill"].amount,
                "match_type": m["match"].match_type,
                "confidence": m["match"].confidence,
                "notes": m["match"].notes,
            }
            for m in result["matches"]
        ],
    }


@router.get("/history")
async def get_history(db: Session = Depends(get_db)):
    runs = db.query(ReconciliationRun).order_by(ReconciliationRun.run_date.desc()).all()
    return [
        {
            "id": r.id,
            "run_date": r.run_date.isoformat(),
            "statement_month": r.statement_month,
            "matched": r.matched_count,
            "unmatched_transactions": r.unmatched_transactions,
            "unmatched_bills": r.unmatched_bills,
            "discrepancy": r.discrepancy,
            "total_statement_amount": r.total_statement_amount,
            "total_bill_amount": r.total_bill_amount,
        }
        for r in runs
    ]


@router.get("/unmatched")
async def get_unmatched(db: Session = Depends(get_db)):
    unmatched_transactions = db.query(Transaction).filter(Transaction.matched == False).all()
    unmatched_bills = db.query(Bill).filter(Bill.matched == False).all()

    return {
        "transactions": [
            {
                "id": t.id,
                "date": t.date.isoformat(),
                "description": t.description,
                "amount": t.amount,
                "bank": t.statement.bank_name if t.statement else "Unknown",
            }
            for t in unmatched_transactions
        ],
        "bills": [
            {
                "id": b.id,
                "vendor": b.vendor,
                "amount": b.amount,
                "bill_date": b.bill_date.isoformat() if b.bill_date else None,
                "source_type": b.source_type,
            }
            for b in unmatched_bills
        ],
    }
