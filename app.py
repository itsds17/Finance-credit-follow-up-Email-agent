from __future__ import annotations

import os
import sys
from datetime import date, datetime
from pathlib import Path

import pandas as pd
import streamlit as st
from dotenv import load_dotenv

ROOT = Path(__file__).parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from agents.email_generator import generate_email
from agents.email_sender import send_email_detailed
from agents.escalation_engine import EscalationDecision
from agents.legal_notifier import build_legal_review_email
from agents.logger import ensure_db, fetch_logs, insert_log
from agents.trigger_logic import detect_and_stage_overdue, load_invoices_csv
from agents.utils import InvoiceRecord


def normalize_upload(df: pd.DataFrame) -> pd.DataFrame:
    df = df.copy()
    df.columns = [str(c).strip().lower().replace(" ", "_").replace("-", "_") for c in df.columns]
    aliases = {
        "invoice_no.": "invoice_no",
        "invoice_number": "invoice_no",
        "client": "client_name",
        "due": "due_date",
        "follow_up_count": "followup_count",
    }
    return df.rename(columns={c: aliases.get(c, c) for c in df.columns})


def db_path() -> str:
    return os.getenv("SQLITE_DB_PATH", str(ROOT / "logs" / "email_logs.db"))


def legal_emails() -> str:
    return os.getenv("LEGAL_TEAM_EMAILS", "").replace('"', "").replace("'", "").strip()


def _invoice_from_row(row: pd.Series) -> InvoiceRecord:
    return InvoiceRecord(
        row["invoice_no"],
        row["client_name"],
        float(row["amount"]),
        datetime.strptime(row["due_date"], "%Y-%m-%d").date(),
        row["email"],
        int(row["followup_count"]),
    )


def _generate_for_row(row: pd.Series) -> dict:
    inv = _invoice_from_row(row)
    esc = EscalationDecision(int(row["stage"]), row["tone"], row["action"], row["badge_color"])
    g = generate_email(inv, esc, int(row["overdue_days"]))
    return {"subject": g.subject, "body": g.body, "model": g.model}


def _generate_legal_for_row(row: pd.Series, today: date) -> dict:
    inv = _invoice_from_row(row)
    msg = build_legal_review_email(inv, int(row["overdue_days"]), today)
    return {"subject": msg.subject, "body": msg.body}


def _inject_premium_css() -> None:
    st.markdown(
        """
        <style>
            .block-container {
                padding-top: 1.1rem;
                max-width: 1360px;
            }
            .stApp {
                background:
                    radial-gradient(1200px 500px at 5% -10%, rgba(139, 92, 246, 0.18), transparent 50%),
                    radial-gradient(1000px 500px at 95% -20%, rgba(56, 189, 248, 0.15), transparent 45%),
                    linear-gradient(180deg, #0a1022 0%, #0b1328 55%, #0d1730 100%);
            }
            .top-card {
                background: linear-gradient(130deg, rgba(20, 28, 51, 0.92), rgba(14, 21, 43, 0.94));
                border: 1px solid rgba(148, 163, 184, 0.24);
                border-radius: 18px;
                padding: 18px 20px;
                margin-bottom: 12px;
                box-shadow: 0 18px 50px rgba(2, 6, 23, 0.35), inset 0 1px 0 rgba(255, 255, 255, 0.04);
            }
            h1, h2, h3 {
                letter-spacing: 0.1px;
            }
            h1 {
                font-weight: 750 !important;
            }
            p, label, .stCaption {
                color: #cbd5e1 !important;
            }
            [data-testid="stMetric"] {
                border: 1px solid rgba(148, 163, 184, 0.2);
                border-radius: 14px;
                background: linear-gradient(145deg, rgba(22, 32, 60, 0.72), rgba(17, 26, 51, 0.68));
                padding: 10px 12px;
                box-shadow: inset 0 1px 0 rgba(255, 255, 255, 0.03);
            }
            [data-testid="stExpander"] {
                border-radius: 14px;
                border: 1px solid rgba(148, 163, 184, 0.2);
                background: linear-gradient(145deg, rgba(22, 33, 61, 0.62), rgba(17, 26, 51, 0.6));
                overflow: hidden;
            }
            [data-testid="stExpander"] summary {
                font-weight: 600;
            }
            [data-testid="stTabs"] button {
                border-radius: 10px 10px 0 0;
                padding: 8px 14px;
                font-weight: 600;
            }
            [data-testid="stTabs"] button[aria-selected="true"] {
                background: rgba(139, 92, 246, 0.16);
                color: #f5f3ff !important;
            }
            [data-testid="stDataFrame"] {
                border-radius: 12px;
                overflow: hidden;
                border: 1px solid rgba(148, 163, 184, 0.2);
            }
            .stButton button {
                border-radius: 11px;
                font-weight: 600;
                border: 1px solid rgba(148, 163, 184, 0.24);
                transition: all 0.2s ease;
            }
            .stButton button:hover {
                border-color: rgba(167, 139, 250, 0.7);
                transform: translateY(-1px);
            }
            [data-testid="stSidebar"] {display:none;}
        </style>
        """,
        unsafe_allow_html=True,
    )


def main() -> None:
    load_dotenv(dotenv_path=ROOT / ".env", override=True)
    st.set_page_config(page_title="AI Finance Credit Follow-Up Agent", page_icon="📧", layout="wide")
    _inject_premium_css()

    if "generated_emails" not in st.session_state:
        st.session_state.generated_emails = {}
    if "generated_legal_emails" not in st.session_state:
        st.session_state.generated_legal_emails = {}

    st.markdown("<div class='top-card'>", unsafe_allow_html=True)
    st.title("AI Finance Credit Follow-Up Email Agent")
    st.caption("Modern collections workspace with AI drafting, real send, legal escalation and audit trail.")

    cfg1, cfg2, cfg3, cfg4 = st.columns([1.1, 1.2, 1, 1])
    with cfg1:
        use_upload = st.toggle("Use uploaded CSV", value=False)
        uploaded = st.file_uploader("Invoices CSV", type=["csv"], label_visibility="collapsed") if use_upload else None
    with cfg2:
        enable_real_send = st.toggle("Enable REAL Gmail sending", value=False)
        st.caption("Turn off for safe preview only.")
    with cfg3:
        today = st.date_input("Processing date", value=date.today())
    with cfg4:
        st.metric("Legal routing", "Configured" if bool(legal_emails()) else "Not set")
    st.markdown("</div>", unsafe_allow_html=True)

    try:
        if uploaded is not None:
            df = normalize_upload(pd.read_csv(uploaded))
            req = ["invoice_no", "client_name", "amount", "due_date", "email", "followup_count"]
            miss = [c for c in req if c not in df.columns]
            if miss:
                raise ValueError(f"Uploaded CSV missing columns: {miss}. Found: {list(df.columns)}")
        else:
            df = load_invoices_csv(str(ROOT / "data" / "invoices.csv"))
    except Exception as e:
        st.error(f"Failed to load invoices CSV. {e}")
        st.stop()

    triggers = detect_and_stage_overdue(df, today=today)
    rows = []
    for t in triggers:
        rows.append(
            {
                "invoice_no": t.invoice.invoice_no,
                "client_name": t.invoice.client_name,
                "amount": t.invoice.amount,
                "amount_currency": t.invoice.amount_currency,
                "due_date": t.invoice.due_date.isoformat(),
                "email": t.invoice.email,
                "followup_count": t.invoice.followup_count,
                "overdue_days": t.overdue_days,
                "stage": t.escalation.stage if t.escalation else 0,
                "tone": t.escalation.tone if t.escalation else "Not overdue",
                "action": t.escalation.action if t.escalation else "none",
                "badge_color": t.escalation.badge_color if t.escalation else "#64748b",
                "errors": ", ".join(t.validation_errors),
            }
        )
    case_df = pd.DataFrame(rows)
    email_df = case_df[(case_df["action"] == "email") & (case_df["errors"] == "")]
    legal_df = case_df[(case_df["action"] == "legal") & (case_df["errors"] == "")]

    m1, m2, m3, m4 = st.columns(4)
    m1.metric("Total invoices", len(case_df))
    m2.metric("Email follow-ups", len(email_df))
    m3.metric("Legal review", len(legal_df))
    m4.metric("Invalid rows", int((case_df["errors"] != "").sum()))

    tab1, tab2, tab3, tab4 = st.tabs(["Overview", "Follow-Up Emails", "Legal Review", "Audit Logs"])

    with tab1:
        st.info("Use the **Follow-Up Emails** tab for Generate/Send actions, and **Legal Review** tab for Stage 5 notifications.")
        st.dataframe(
            case_df[["invoice_no", "client_name", "amount_currency", "due_date", "overdue_days", "stage", "tone", "email"]],
            use_container_width=True,
            hide_index=True,
        )
        if not case_df.empty:
            stage_counts = case_df[case_df["stage"] > 0]["stage"].value_counts().sort_index()
            if not stage_counts.empty:
                st.bar_chart(stage_counts)

    with tab2:
        st.markdown("### Email Actions")
        a1, a2 = st.columns([1.2, 2])
        with a1:
            if st.button("Generate all overdue emails", type="primary"):
                if email_df.empty:
                    st.warning("No overdue cases available for generation.")
                else:
                    for _, row in email_df.iterrows():
                        inv_no = row["invoice_no"]
                        data = _generate_for_row(row)
                        st.session_state.generated_emails[inv_no] = data
                        insert_log(
                            db_path(),
                            client=row["client_name"],
                            invoice=inv_no,
                            recipient=row["email"],
                            stage=int(row["stage"]),
                            tone=row["tone"],
                            status="generated",
                        )
                    st.success("Generated emails for all overdue cases.")
        with a2:
            st.caption("Open any invoice card below to send real Gmail emails.")

        if email_df.empty:
            st.info("No overdue cases eligible for follow-up email. Check your CSV dates/columns.")
        for _, row in email_df.iterrows():
            inv_no = row["invoice_no"]
            with st.expander(f"{inv_no} - {row['client_name']} - {row['amount_currency']} - {row['overdue_days']} days"):
                c1, c2, _ = st.columns([1, 1, 2])
                with c1:
                    if st.button(f"Generate / Refresh ({inv_no})", key=f"gen_{inv_no}"):
                        data = _generate_for_row(row)
                        st.session_state.generated_emails[inv_no] = data
                        insert_log(db_path(), client=row["client_name"], invoice=inv_no, recipient=row["email"], stage=int(row["stage"]), tone=row["tone"], status="generated")
                        st.success("Email generated.")
                with c2:
                    if st.button(f"Send Real Email ({inv_no})", key=f"send_{inv_no}"):
                        if not enable_real_send:
                            st.error("Enable REAL Gmail sending first.")
                        else:
                            data = st.session_state.generated_emails.get(inv_no)
                            if not data:
                                data = _generate_for_row(row)
                                st.session_state.generated_emails[inv_no] = data
                                insert_log(db_path(), client=row["client_name"], invoice=inv_no, recipient=row["email"], stage=int(row["stage"]), tone=row["tone"], status="generated")
                            ok, err = send_email_detailed(row["email"], data["subject"], data["body"])
                            insert_log(
                                db_path(),
                                client=row["client_name"],
                                invoice=inv_no,
                                recipient=row["email"],
                                stage=int(row["stage"]),
                                tone=row["tone"],
                                status="sent" if ok else "failed",
                                error_message=err or "",
                            )
                            st.success("Email sent." if ok else f"Send failed: {err}")

                data = st.session_state.generated_emails.get(inv_no)
                if data:
                    st.text_input("Subject", data["subject"], key=f"sub_{inv_no}")
                    st.text_area("Body", data["body"], key=f"body_{inv_no}", height=220)

    with tab3:
        st.caption("Stage 5 cases are routed to legal notifications.")
        if legal_df.empty:
            st.info("No legal review cases.")
        else:
            if not legal_emails():
                st.warning("LEGAL_TEAM_EMAILS is not configured in .env.")
            for _, row in legal_df.iterrows():
                with st.expander(f"Notify legal: {row['invoice_no']} - {row['client_name']}"):
                    inv_no = row["invoice_no"]
                    b1, b2, _ = st.columns([1, 1, 2])
                    with b1:
                        if st.button(f"Generate Legal Email ({inv_no})", key=f"legal_gen_{inv_no}"):
                            data = _generate_legal_for_row(row, today)
                            st.session_state.generated_legal_emails[inv_no] = data
                            insert_log(
                                db_path(),
                                client=row["client_name"],
                                invoice=inv_no,
                                recipient=legal_emails(),
                                stage=5,
                                tone="Legal Review",
                                status="legal_generated",
                            )
                            st.success("Legal email generated.")
                    with b2:
                        if st.button(f"Send Legal Review Email ({inv_no})", key=f"legal_{inv_no}"):
                            if not enable_real_send:
                                st.error("Enable REAL Gmail sending first.")
                            elif not legal_emails():
                                st.error("LEGAL_TEAM_EMAILS is not configured in .env.")
                            else:
                                data = st.session_state.generated_legal_emails.get(inv_no)
                                if not data:
                                    data = _generate_legal_for_row(row, today)
                                    st.session_state.generated_legal_emails[inv_no] = data
                                    insert_log(
                                        db_path(),
                                        client=row["client_name"],
                                        invoice=inv_no,
                                        recipient=legal_emails(),
                                        stage=5,
                                        tone="Legal Review",
                                        status="legal_generated",
                                    )

                                ok_all, err = True, None
                                for rcp in [e.strip() for e in legal_emails().split(",") if e.strip()]:
                                    ok, er = send_email_detailed(rcp, data["subject"], data["body"])
                                    if not ok:
                                        ok_all, err = False, er
                                        break
                                insert_log(
                                    db_path(),
                                    client=row["client_name"],
                                    invoice=inv_no,
                                    recipient=legal_emails(),
                                    stage=5,
                                    tone="Legal Review",
                                    status="legal_sent" if ok_all else "legal_failed",
                                    error_message=err or "",
                                )
                                st.success("Legal email sent." if ok_all else f"Legal email failed: {err}")

                    legal_data = st.session_state.generated_legal_emails.get(inv_no)
                    if legal_data:
                        st.text_input("Legal Subject", legal_data["subject"], key=f"legal_sub_{inv_no}")
                        st.text_area("Legal Body", legal_data["body"], key=f"legal_body_{inv_no}", height=220)

    with tab4:
        ensure_db(db_path())
        logs = fetch_logs(db_path())
        if not logs:
            st.info("No logs yet.")
        else:
            log_df = pd.DataFrame([x.__dict__ for x in logs])
            st.dataframe(log_df, hide_index=True, use_container_width=True)
            st.download_button(
                "Download logs CSV",
                data=log_df.to_csv(index=False).encode("utf-8"),
                file_name="email_audit_logs.csv",
                mime="text/csv",
            )


if __name__ == "__main__":
    main()

