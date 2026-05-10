from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from typing import Optional


@dataclass(frozen=True)
class EscalationDecision:
    stage: int
    tone: str
    action: str
    badge_color: str


def get_overdue_days(due_date: date, today: Optional[date] = None) -> int:
    today = today or date.today()
    return max((today - due_date).days, 0)


def decide_stage(days: int) -> Optional[EscalationDecision]:
    if days <= 0:
        return None
    if 1 <= days <= 7:
        return EscalationDecision(1, "Warm & Friendly", "email", "#22c55e")
    if 8 <= days <= 14:
        return EscalationDecision(2, "Polite but Firm", "email", "#3b82f6")
    if 15 <= days <= 21:
        return EscalationDecision(3, "Formal & Serious", "email", "#f59e0b")
    if 22 <= days <= 30:
        return EscalationDecision(4, "Stern & Urgent", "email", "#ef4444")
    return EscalationDecision(5, "Legal Review", "legal", "#7c3aed")

