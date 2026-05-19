from apscheduler.schedulers.background import BackgroundScheduler
from datetime import datetime
from sqlalchemy.orm import Session
from .database import SessionLocal
from .matcher import reconcile
import os

scheduler = BackgroundScheduler()


def auto_reconcile():
    current_month = datetime.now().strftime("%Y-%m")

    db = SessionLocal()
    try:
        result = reconcile(db, current_month)

        from .models import ReconciliationRun
        run = ReconciliationRun(
            statement_month=current_month,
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

        print(f"[{datetime.now()}] Auto-reconciliation complete: {result['matched_count']} matches, ${result['discrepancy']:.2f} discrepancy")
    except Exception as e:
        print(f"[{datetime.now()}] Auto-reconciliation failed: {e}")
    finally:
        db.close()


def start_scheduler():
    scheduler.add_job(
        auto_reconcile,
        "cron",
        day=1,
        hour=2,
        minute=0,
        id="monthly_reconciliation",
        replace_existing=True,
    )
    scheduler.start()
    print("Scheduler started: monthly reconciliation on 1st of each month at 2:00 AM")


def stop_scheduler():
    scheduler.shutdown()
