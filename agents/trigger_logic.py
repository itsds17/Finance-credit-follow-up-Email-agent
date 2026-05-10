from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from typing import Optional, Tuple

import pandas as pd

from agents.escalation_engine import EscalationDecision, decide_stage, get_overdue_days
from agents.utils import InvoiceRecord, parse_date, sanitize_text, validate_email

REQUIRED_COLUMNS = ["invoice_no", "client_name", "amount", "due_date", "email", "followup_count"]


@dataclass(frozen=True)
class TriggeredInvoice:
    invoice: InvoiceRecord
    overdue_days: int
    escalation: Optional[EscalationDecision]
    validation_errors: Tuple[str, ...]


def load_invoices_csv(path: str) -> pd.DataFrame:
    df = pd.read_csv(path)
    missing = [c for c in REQUIRED_COLUMNS if c not in df.columns]
    if missing:
        raise ValueError(f"CSV is missing required columns: {missing}")
    return df


def _row_to_triggered(row: pd.Series, today: date) -> TriggeredInvoice:
    errors = []
    invoice_no = sanitize_text(str(row.get("invoice_no", "")), 40)
    client_name = sanitize_text(str(row.get("client_name", "")), 120)
    email = validate_email(str(row.get("email", "")))
    if not invoice_no:
        errors.append("invoice_no missing")
    if not client_name:
        errors.append("client_name missing")
    if not email:
        errors.append("email invalid")
    try:
        amount = float(row.get("amount", 0.0))
    except Exception:
        amount = 0.0
    if amount <= 0:
        errors.append("amount invalid")
    try:
        due = parse_date(str(row.get("due_date", "")))
    except Exception:
        due = today
        errors.append("due_date invalid")
    try:
        followup_count = int(row.get("followup_count", 0))
    except Exception:
        followup_count = 0

    inv = InvoiceRecord(
        invoice_no=invoice_no,
        client_name=client_name,
        amount=amount,
        due_date=due,
        email=email or "",
        followup_count=max(0, followup_count),
    )
    days = get_overdue_days(inv.due_date, today)
    esc = decide_stage(days) if not errors else None
    return TriggeredInvoice(inv, days, esc, tuple(errors))


def detect_and_stage_overdue(df: pd.DataFrame, today: Optional[date] = None) -> list[TriggeredInvoice]:
    today = today or date.today()
    return [_row_to_triggered(row, today) for _, row in df.iterrows()]

