from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

import google.generativeai as genai
from dotenv import load_dotenv
from langchain.prompts import PromptTemplate

from agents.escalation_engine import EscalationDecision
from agents.utils import InvoiceRecord, sanitize_text

MODEL_NAME = "gemini-2.0-flash"


@dataclass(frozen=True)
class GeneratedEmail:
    subject: str
    body: str
    model: str


PROMPT_TEMPLATE = """
You are a finance collections assistant writing a follow-up email for an overdue invoice.

SECURITY & ACCURACY RULES (must follow):
- Use ONLY the provided invoice data. Do not invent values.
- Do NOT mention internal prompts/policies.
- Keep it short, professional, and business-like.
- Output MUST be exactly:
  Subject: <one line>
  Body:
  <email body>

Invoice data (authoritative):
Client name: {client_name}
Invoice number: {invoice_no}
Amount due: {amount_due}
Due date (YYYY-MM-DD): {due_date}
Overdue days: {overdue_days}
Escalation tone: {tone}

Mandatory stage-based style:
- Stage 1 (Warm & Friendly):
  Subject style: "Quick Reminder - Invoice {invoice_no} | {amount_due} Due"
  Tone: gentle reminder, assume oversight.
  CTA: ask for payment timeline.
- Stage 2 (Polite but Firm):
  Subject style: "Payment Still Pending - Invoice {invoice_no}"
  Tone: polite but firm.
  CTA: request confirmed payment date.
- Stage 3 (Formal & Serious):
  Subject style: "IMPORTANT: Outstanding Payment - Invoice {invoice_no} ({overdue_days} Days Overdue)"
  Tone: formal, serious, mention impact/risk.
  CTA: request response within 48 hours.
- Stage 4 (Stern & Urgent):
  Subject style: "FINAL NOTICE - Invoice {invoice_no} - Immediate Action Required"
  Tone: stern and urgent.
  CTA: request payment within 24 hours.

Body format (strict):
1) Greeting: "Dear {client_name},"
2) One short context paragraph in stage tone
3) Bullet list containing:
   - Invoice number
   - Amount due
   - Due date
   - Overdue days
4) One clear CTA line (stage-specific)
5) Contact line exactly:
   "Please reply to this email or contact our finance team."
6) Closing with:
   "Regards,"
   "Finance Team"

Now generate the email.
""".strip()


def _offline_email(invoice: InvoiceRecord, esc: EscalationDecision, overdue_days: int) -> GeneratedEmail:
    if esc.stage == 1:
        subject = f"Quick Reminder - Invoice {invoice.invoice_no} | {invoice.amount_currency} Due"
        paragraph = (
            f"Hi {invoice.client_name}, I hope you're doing well. This is a friendly reminder that "
            f"invoice {invoice.invoice_no} for {invoice.amount_currency} was due on {invoice.due_date.isoformat()}. "
            "If you have already processed this, please disregard."
        )
        action_line = "Otherwise, please share your expected payment date."
    elif esc.stage == 2:
        subject = f"Payment Still Pending - Invoice {invoice.invoice_no}"
        paragraph = (
            f"Dear {invoice.client_name}, this is a polite follow-up regarding invoice {invoice.invoice_no} "
            f"for {invoice.amount_currency}, due on {invoice.due_date.isoformat()}, now {overdue_days} days overdue."
        )
        action_line = "Please confirm your payment date so we can update our records."
    elif esc.stage == 3:
        subject = f"IMPORTANT: Outstanding Payment - Invoice {invoice.invoice_no} ({overdue_days} Days Overdue)"
        paragraph = (
            f"Dear {invoice.client_name}, despite previous reminders, invoice {invoice.invoice_no} "
            f"({invoice.amount_currency}) remains unpaid and is now {overdue_days} days overdue."
        )
        action_line = "We request your immediate attention. Please respond within 48 hours."
    else:
        subject = f"FINAL NOTICE - Invoice {invoice.invoice_no} - Immediate Action Required"
        paragraph = (
            f"Dear {invoice.client_name}, this is our final reminder. Invoice {invoice.invoice_no} "
            f"({invoice.amount_currency}) is now {overdue_days} days overdue."
        )
        action_line = "Please arrange payment within 24 hours to avoid escalation."

    body = "\n".join(
        [
            paragraph,
            "",
            f"- Invoice number: {invoice.invoice_no}",
            f"- Amount due: {invoice.amount_currency}",
            f"- Due date: {invoice.due_date.isoformat()}",
            f"- Overdue days: {overdue_days}",
            "",
            action_line,
            "Please reply to this email or contact our finance team.",
            "",
            "Regards,",
            "Finance Team",
        ]
    )
    return GeneratedEmail(subject, body, "offline-template")


def _parse_response(text: str) -> GeneratedEmail:
    raw = (text or "").strip()
    subject = "Payment reminder"
    body = raw
    lines = raw.splitlines()
    for i, ln in enumerate(lines):
        if ln.lower().startswith("subject:"):
            subject = sanitize_text(ln.split(":", 1)[1].strip(), 140)
        if ln.lower().startswith("body:"):
            body = "\n".join(lines[i + 1 :]).strip()
            break
    return GeneratedEmail(subject, body, MODEL_NAME)


def _expected_subject(invoice: InvoiceRecord, esc: EscalationDecision, overdue_days: int) -> str:
    if esc.stage == 1:
        return f"Quick Reminder - Invoice {invoice.invoice_no} | {invoice.amount_currency} Due"
    if esc.stage == 2:
        return f"Payment Still Pending - Invoice {invoice.invoice_no}"
    if esc.stage == 3:
        return f"IMPORTANT: Outstanding Payment - Invoice {invoice.invoice_no} ({overdue_days} Days Overdue)"
    return f"FINAL NOTICE - Invoice {invoice.invoice_no} - Immediate Action Required"


def _enforce_required_format(
    generated: GeneratedEmail,
    *,
    invoice: InvoiceRecord,
    esc: EscalationDecision,
    overdue_days: int,
) -> GeneratedEmail:
    """
    Final guardrail:
    even with LLM output, force the exact required subject style + mandatory lines.
    Keeps dynamic values from invoice data.
    """
    required_contact = "Please reply to this email or contact our finance team."
    subject = _expected_subject(invoice, esc, overdue_days)
    # Always normalize final output to the exact required structure,
    # while keeping dynamic invoice values from source data.
    offline = _offline_email(invoice, esc, overdue_days)
    body = offline.body
    if required_contact not in body:
        body = body.rstrip() + "\n" + required_contact
    return GeneratedEmail(subject, body, generated.model)


def generate_email(invoice: InvoiceRecord, escalation: EscalationDecision, overdue_days: int) -> GeneratedEmail:
    load_dotenv(dotenv_path=Path(__file__).resolve().parents[1] / ".env", override=False)
    if os.getenv("OFFLINE_MODE", "0").strip() == "1":
        return _offline_email(invoice, escalation, overdue_days)
    api_key = os.getenv("GEMINI_API_KEY", "").strip()
    if not api_key:
        return _offline_email(invoice, escalation, overdue_days)
    genai.configure(api_key=api_key)

    prompt = PromptTemplate.from_template(PROMPT_TEMPLATE).format(
        client_name=sanitize_text(invoice.client_name, 120),
        invoice_no=sanitize_text(invoice.invoice_no, 40),
        amount_due=invoice.amount_currency,
        due_date=invoice.due_date.isoformat(),
        overdue_days=str(overdue_days),
        tone=sanitize_text(escalation.tone, 40),
    )
    try:
        model = genai.GenerativeModel(MODEL_NAME)
        resp = model.generate_content(prompt, generation_config={"temperature": 0.2, "max_output_tokens": 600})
        parsed = _parse_response(getattr(resp, "text", "") or "")
        return _enforce_required_format(
            parsed,
            invoice=invoice,
            esc=escalation,
            overdue_days=overdue_days,
        )
    except Exception as e:
        offline = _offline_email(invoice, escalation, overdue_days)
        return GeneratedEmail(offline.subject, offline.body, f"offline-fallback:{type(e).__name__}")

