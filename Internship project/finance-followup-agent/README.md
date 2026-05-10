# AI Finance Credit Follow-Up Email Agent

Streamlit-based finance assistant that:
- reads invoice CSV data
- detects overdue invoices
- applies escalation stages
- generates stage-appropriate email drafts (Gemini + enforced template)
- sends real emails via Gmail SMTP
- logs all events to SQLite

## Features Checklist

- Data ingestion from CSV (`pandas`)
- Overdue and escalation logic (Stage 1 to Stage 5 legal flag)
- AI email generation using Gemini
- Strict output formatting for client follow-up emails
- Real Gmail sending (`smtplib` + STARTTLS)
- TEST_MODE whitelist protection
- Legal escalation email flow
- SQLite audit trail with status/error
- Streamlit dashboard with metrics, tabs, and logs CSV download

## Project Structure

```
finance-followup-agent/
├── app.py
├── requirements.txt
├── .env.example
├── .gitignore
├── README.md
├── data/
│   └── invoices.csv
├── logs/
├── agents/
│   ├── escalation_engine.py
│   ├── trigger_logic.py
│   ├── email_generator.py
│   ├── email_sender.py
│   ├── legal_notifier.py
│   ├── logger.py
│   ├── utils.py
│   └── templates.py
└── .streamlit/
    └── config.toml
```

## Setup

```bash
pip install -r requirements.txt
```

Create `.env` from `.env.example` and fill credentials:
- `GEMINI_API_KEY`
- `EMAIL_ADDRESS`
- `EMAIL_PASSWORD` (Gmail app password)

Then run:

```bash
streamlit run app.py
```

## Gmail Notes

- SMTP Host: `smtp.gmail.com`
- Port: `587`
- Security: `starttls()`
- Use Google App Password (recommended with 2FA enabled)

## Safety & Security

- No hardcoded credentials
- `.env` ignored via `.gitignore`
- TEST_MODE recipient whitelist supported
- Input validation and sanitization in `agents/utils.py`
- Error-safe logging for email failures

## Technical Stack & Decision Log

| Disclosure | What is used in this project | Why this choice |
|---|---|---|
| LLM Chosen | Gemini (`gemini-2.0-flash`) via `google-generativeai` | Fast generation, good cost/performance for short business emails |
| Agent Framework | Modular Python agent-style architecture with `langchain` PromptTemplate | Simple, beginner-friendly, clear separation of escalation/generation/sending/logging |
| Prompt Design | Structured stage-aware prompt + deterministic post-format guardrails in `email_generator.py` | Keeps outputs consistent with required escalation email format |
| Security Mitigations | `.env` + dotenv, test whitelist, local SQLite logs, input sanitization | Reduces accidental exposure/spam and improves safe testing |

### Agent flow (high-level)

1. CSV invoices loaded from sample/upload source  
2. Overdue days computed and escalation stage assigned  
3. For Stage 1–4, follow-up email is generated in required format  
4. For Stage 5, legal notification email can be generated and sent  
5. SMTP delivery attempted (respecting TEST_MODE settings)  
6. All actions logged to SQLite with status/error details

## Security Risk Mitigation

| Risk | Description | Mitigation Strategy |
|---|---|---|
| Prompt Injection | Malicious text manipulates model behavior | Input sanitization + strict prompt constraints + post-format enforcement |
| Data Privacy / PII | Invoice data may include sensitive details | Local processing, minimal storage, controlled audit logs |
| API Key Exposure | Secrets leaked in code/repo | `.env` usage only, `.gitignore` excludes secret files |
| Hallucination Risk | Model invents values/content | Use source-grounded fields + forced output formatting fallback |
| Unauthorized Use | Any user could trigger sending | TEST_MODE + allowed recipients whitelist for controlled testing |
| Email Spoofing / Mis-send | Wrong recipients or sender misuse | SMTP auth via configured account, recipient validation, auditable send logs |
