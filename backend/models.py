from sqlalchemy import Column, Integer, String, Float, DateTime, Text, ForeignKey, Boolean
from sqlalchemy.orm import relationship
from datetime import datetime
from .database import Base


class BankStatement(Base):
    __tablename__ = "bank_statements"

    id = Column(Integer, primary_key=True, index=True)
    filename = Column(String, nullable=False)
    bank_name = Column(String, nullable=False)
    statement_month = Column(String, nullable=False)
    uploaded_at = Column(DateTime, default=datetime.utcnow)
    transactions = relationship("Transaction", back_populates="statement", cascade="all, delete-orphan")


class Transaction(Base):
    __tablename__ = "transactions"

    id = Column(Integer, primary_key=True, index=True)
    statement_id = Column(Integer, ForeignKey("bank_statements.id"))
    date = Column(DateTime, nullable=False)
    description = Column(String, nullable=False)
    amount = Column(Float, nullable=False)
    category = Column(String, nullable=True)
    matched = Column(Boolean, default=False)
    match_id = Column(Integer, ForeignKey("matches.id"), nullable=True)
    statement = relationship("BankStatement", back_populates="transactions")
    match = relationship("Match", back_populates="transaction", foreign_keys="Match.transaction_id")


class Bill(Base):
    __tablename__ = "bills"

    id = Column(Integer, primary_key=True, index=True)
    filename = Column(String, nullable=False)
    source_type = Column(String, nullable=False)
    vendor = Column(String, nullable=True)
    bill_date = Column(DateTime, nullable=True)
    amount = Column(Float, nullable=True)
    extracted_text = Column(Text, nullable=True)
    uploaded_at = Column(DateTime, default=datetime.utcnow)
    matched = Column(Boolean, default=False)
    match_id = Column(Integer, ForeignKey("matches.id"), nullable=True)
    match = relationship("Match", back_populates="bill", foreign_keys="Match.bill_id")


class Match(Base):
    __tablename__ = "matches"

    id = Column(Integer, primary_key=True, index=True)
    transaction_id = Column(Integer, ForeignKey("transactions.id"), nullable=True)
    bill_id = Column(Integer, ForeignKey("bills.id"), nullable=True)
    match_type = Column(String, nullable=False)
    confidence = Column(Float, nullable=False)
    amount_diff = Column(Float, nullable=True)
    date_diff_days = Column(Integer, nullable=True)
    notes = Column(Text, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)
    transaction = relationship("Transaction", back_populates="match", foreign_keys="Match.transaction_id")
    bill = relationship("Bill", back_populates="match", foreign_keys="Match.bill_id")


class ReconciliationRun(Base):
    __tablename__ = "reconciliation_runs"

    id = Column(Integer, primary_key=True, index=True)
    run_date = Column(DateTime, default=datetime.utcnow)
    statement_month = Column(String, nullable=False)
    total_transactions = Column(Integer, default=0)
    total_bills = Column(Integer, default=0)
    matched_count = Column(Integer, default=0)
    unmatched_transactions = Column(Integer, default=0)
    unmatched_bills = Column(Integer, default=0)
    total_statement_amount = Column(Float, default=0)
    total_bill_amount = Column(Float, default=0)
    discrepancy = Column(Float, default=0)
    status = Column(String, default="completed")
