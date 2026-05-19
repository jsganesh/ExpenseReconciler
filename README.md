# Expense Reconciler

Automatically match bank/credit card statements against bills and receipts. Works on Mac and Windows.

## Features

- Upload CSV bank statements from 6+ banks/cards
- Upload bills as PDF, images, scans, or email confirmations
- OCR support for scanned receipts (Tesseract)
- Exact + fuzzy matching (amount, date, vendor text)
- Web UI for easy management
- Monthly auto-reconciliation scheduler
- Full history tracking

## Quick Start

### Option 1: Docker (Recommended)

```bash
docker-compose up -d
```

Open http://localhost:8000

### Option 2: Local Python

```bash
# Install Tesseract OCR
# Mac:
brew install tesseract
# Windows: Download from https://github.com/UB-Mannheim/tesseract/wiki

# Setup
python -m venv venv
source venv/bin/activate  # Windows: venv\Scripts\activate
pip install -r requirements.txt

# Run
uvicorn backend.main:app --reload
```

Open http://localhost:8000

## Usage

1. **Upload Statements**: Go to `/upload`, select your bank, month, and CSV file
2. **Upload Bills**: Upload PDFs, images, scans, or email confirmations
3. **Reconcile**: Go to `/reconcile`, select the month, and run matching
4. **Review**: Check matched/unmatched items and discrepancies
5. **History**: View past reconciliation runs at `/history`

## CSV Format

Your bank CSV should have columns like:
- Date (any common format)
- Description/Merchant
- Amount (or separate Debit/Credit columns)
- Category (optional)

The parser auto-detects column names.

## Matching Logic

| Type | Criteria |
|------|----------|
| Exact | Amount matches within $0.01, date within 7 days, vendor text 75%+ match |
| Fuzzy | Amount within $5, date within 14 days, good text match |
| Amount Only | Exact amount, high text match, date unclear |

## Scheduler

Auto-reconciliation runs on the 1st of each month at 2:00 AM. Configure in `backend/scheduler.py`.

## Project Structure

```
expense_reconciler/
├── backend/
│   ├── main.py              # FastAPI app
│   ├── models.py            # Database models
│   ├── database.py          # SQLite setup
│   ├── matcher.py           # Matching engine
│   ├── scheduler.py         # Monthly automation
│   ├── parsers/             # CSV, PDF, OCR parsers
│   └── routes/              # API endpoints
├── frontend/
│   ├── templates/           # HTML + HTMX
│   └── static/              # CSS, JS
├── data/                    # SQLite database
├── uploads/                 # Uploaded files
├── Dockerfile
├── docker-compose.yml
└── requirements.txt
```
