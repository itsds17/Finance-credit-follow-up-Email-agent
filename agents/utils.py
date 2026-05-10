from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import date, datetime
from typing import Optional

EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


@dataclass(frozen=True)
class InvoiceRecord:
    invoice_no: str
    client_name: str
    amount: float
    due_date: date
    email: str
    followup_count: int

    @property
    def amount_currency(self) -> str:
        return f"${self.amount:,.2f}"


def sanitize_text(value: str, max_len: int = 200) -> str:
    txt = (value or "").strip()
    txt = re.sub(r"[\r\n\t]+", " ", txt)
    txt = re.sub(r"\s{2,}", " ", txt)
    return txt[:max_len]


def validate_email(value: str) -> Optional[str]:
    v = sanitize_text(value, max_len=254)
    if EMAIL_RE.match(v):
        return v
    return None


def parse_date(value: str) -> date:
    return datetime.strptime(value.strip(), "%Y-%m-%d").date()

