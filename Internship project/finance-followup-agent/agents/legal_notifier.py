from __future__ import annotations

from dataclasses import dataclass
from datetime import date

from agents.utils import InvoiceRecord


@dataclass(frozen=True)
class LegalNotificationEmail:
    subject: str
    body: str


def build_legal_review_email(invoice: InvoiceRecord, overdue_days: int, today: date) -> LegalNotificationEmail:
    # Legal flag (30+ days) should be an internal legal-review notification,
    # not a Stage-4 final notice to client.
    subject = f"[Legal Review Required] Invoice {invoice.invoice_no} - {invoice.client_name}"
    body = "\n".join(
        [
            f"Dear {invoice.client_name},",
            "",
            f"Your account has been flagged for legal escalation due to non-payment beyond 30 days.",
            f"Invoice {invoice.invoice_no} remains pending and is now {overdue_days} days overdue.",
            "",
            f"- Invoice number: {invoice.invoice_no}",
            f"- Amount due: {invoice.amount_currency}",
            f"- Due date: {invoice.due_date.isoformat()}",
            f"- Overdue days: {overdue_days}",
            f"- Flag date: {today.isoformat()}",
            "",
            "This is a final escalation notice from the finance and recovery desk.",
            "Please clear the outstanding amount immediately to avoid legal and recovery action.",
            "",
            "Please reply with payment confirmation or your expected payment date today.",
            "Please reply to this email or contact our finance team.",
            "",
            "Regards,",
            "Finance & Recovery Team",
        ]
    )
    return LegalNotificationEmail(subject, body)

