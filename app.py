import sqlite3
import re
from datetime import date
from pathlib import Path

import pandas as pd
import plotly.express as px
import streamlit as st

from utils.database import initialise_database

from modules.procurement_data import get_available_rfqs, get_rfq_context
from modules.ai_assistant import (
    generate_procurement_answer,
    validate_quotation_references,
)
from modules.document_processing import has_readable_text
from modules.payment_terms import payment_milestones_match
from modules.verification import (
    verify_quotation_facts,
    verify_narrative_claims,
    verify_numerical_claims,
)
# ---------------------------------
# PAGE CONFIGURATION
# ---------------------------------

st.set_page_config(
    page_title="UrbanOps AI",
    page_icon="🏗️",
    layout="wide"
)

BASE_DIR = Path(__file__).resolve().parent
DB_PATH = BASE_DIR / "database" / "urbanops.db"

initialise_database()


def extract_project_information(text):

    information = {}

    patterns = {
        "Project Name": r"Project Name:\s*(.+)",
        "Project Code": r"Project Code:\s*(.+)",
        "Location": r"Location:\s*(.+)",
        "Project Type": r"Project Type:\s*(.+)",
        "Project Manager": r"Project Manager:\s*(.+)",
        "Project Status": r"Project Status:\s*(.+)",
        "Planned Start Date": r"Planned Start Date:\s*(.+)",
        "Expected Completion Date": r"Expected Completion Date:\s*(.+)",
        "RFQ Number": r"RFQ Number:\s*(.+)",
        "Submission Deadline": r"Submission Deadline:\s*(.+)",
        "Actual Progress": r"Actual Progress:\s*(.+)",
        "Planned Progress": r"Planned Progress:\s*(.+)",
        "Reported Delay": r"Reported Delay:\s*(.+)",
        "Required Delivery Period": r"Required Delivery Period:\s*(.+)",
        "Payment Terms Requested": r"Payment Terms Requested:\s*(.+)",
    }

    for field, pattern in patterns.items():

        match = re.search(
            pattern,
            text,
            re.IGNORECASE
        )

        if match:
            information[field] = match.group(1).strip()

    return information

def extract_vendor_quotations(text):
    """Extract vendor quotations from row-based or column-based PDF text."""
    quotations = []
    start_marker = "5. Illustrative Vendor Quotations"
    end_marker = "6. Risks and Action Items"

    if start_marker not in text:
        return quotations

    section = text.split(start_marker, 1)[1]
    if end_marker in section:
        section = section.split(end_marker, 1)[0]

    lines = [re.sub(r"\s+", " ", line).strip() for line in section.splitlines()]
    lines = [line for line in lines if line]

    row_pattern = re.compile(
        r"^(.+?)\s+(?:(?:₹|Rs\.?|INR)\s*)?"
        r"((?:\d{1,3}(?:,\d{2,3})+|\d+)(?:\.\d{1,2})?)"
        r"\s+(\d+)\s*(?:days?)?\s+(.+)$", re.IGNORECASE
    )
    amount_pattern = re.compile(
        r"^(?:(?:₹|Rs\.?|INR)\s*)?"
        r"((?:\d{1,3}(?:,\d{2,3})+|\d+)(?:\.\d{1,2})?)$",
        re.IGNORECASE
    )
    delivery_pattern = re.compile(r"^(\d+)\s*(?:days?|d)?$", re.IGNORECASE)
    ignored = {
        "vendor", "vendor (fictional)", "quotation (inr)",
        "quotation amount (inr)", "delivery", "delivery period", "payment terms"
    }

    i = 0
    while i < len(lines):
        line = lines[i]
        row = row_pattern.match(line)
        if row:
            vendor, amount_text, days_text, terms = row.groups()
            amount = float(amount_text.replace(",", ""))
            days = int(days_text)
            if vendor.strip() and amount > 0 and days > 0:
                quotations.append({
                    "Vendor Name": vendor.strip(),
                    "Quotation Amount (INR)": amount,
                    "Delivery Period (Days)": days,
                    "Payment Terms": terms.strip()
                })
            i += 1
            continue

        # Some PDF tables are extracted as one cell per line.
        if line.lower() in ignored or i + 3 >= len(lines):
            i += 1
            continue

        amount_match = amount_pattern.match(lines[i + 1])
        days_match = delivery_pattern.match(lines[i + 2])
        if amount_match and days_match:
            amount = float(amount_match.group(1).replace(",", ""))
            days = int(days_match.group(1))
            terms = lines[i + 3].strip()
            if amount > 0 and days > 0 and terms.lower() not in ignored:
                quotations.append({
                    "Vendor Name": line,
                    "Quotation Amount (INR)": amount,
                    "Delivery Period (Days)": days,
                    "Payment Terms": terms
                })
                i += 4
                continue
        i += 1

    return quotations


# ---------------------------------
def analyze_procurement_risks(vendor_quotations, extracted_information):
    """Generate transparent rule-based review flags; not procurement decisions."""
    observations = []

    if not vendor_quotations:
        return observations

    amounts = [item["Quotation Amount (INR)"] for item in vendor_quotations]
    lowest_amount = min(amounts)
    highest_amount = max(amounts)
    price_spread = highest_amount - lowest_amount

    if len(amounts) > 1 and lowest_amount > 0:
        spread_percent = price_spread / lowest_amount * 100
        observations.append({
            "Area": "Price variation",
            "Observation": (
                f"Quotation values range from ₹{lowest_amount:,.0f} "
                f"to ₹{highest_amount:,.0f}; the difference is "
                f"₹{price_spread:,.0f} ({spread_percent:.1f}% above "
                "the lowest quotation)."
            ),
            "Review priority": "Review",
            "Why it matters": (
                "Confirm identical specifications, quantities, taxes, "
                "delivery scope and quality before comparing prices."
            )
        })

    required_text = extracted_information.get("Required Delivery Period", "")
    required_match = re.search(r"(\d+)", required_text)
    required_days = int(required_match.group(1)) if required_match else None

    requested_terms = extracted_information.get("Payment Terms Requested", "")

    def payment_profile(value):
        """Extract simple payment signals without claiming semantic understanding."""
        normalized = re.sub(r"\s+", " ", value.lower()).strip()
        percentages = [int(number) for number in re.findall(
            r"(\d{1,3})\s*(?:%|percent)", normalized
        )]
        advance_match = re.search(
            r"(\d{1,3})\s*(?:%|percent)\s*(?:as\s*)?advance", normalized
        )
        advance_percent = int(advance_match.group(1)) if advance_match else None
        mentions_inspection = "inspection" in normalized
        mentions_delivery = any(word in normalized for word in ("delivery", "dispatch", "receipt"))
        credit_match = re.search(r"(\d+)\s*days?\s*credit", normalized)
        credit_days = int(credit_match.group(1)) if credit_match else None
        return {
            "percentages": percentages,
            "advance_percent": advance_percent,
            "mentions_inspection": mentions_inspection,
            "mentions_delivery": mentions_delivery,
            "credit_days": credit_days,
            "has_percentage_detail": bool(percentages),
        }

    requested_profile = payment_profile(requested_terms)

    for item in vendor_quotations:
        vendor = item["Vendor Name"]
        days = item["Delivery Period (Days)"]
        terms = item["Payment Terms"]
        offered_profile = payment_profile(terms)

        if required_days is not None and days > required_days:
            observations.append({
                "Area": "Delivery commitment",
                "Observation": (
                    f"{vendor} offers {days} days, exceeding the "
                    f"stated requirement of {required_days} days."
                ),
                "Review priority": "High",
                "Why it matters": (
                    "Confirm whether the longer delivery period is "
                    "acceptable for the project schedule."
                )
            })

        if offered_profile["advance_percent"] == 100 or "100% advance" in terms.lower() or "100 percent advance" in terms.lower():
            observations.append({
                "Area": "Payment terms",
                "Observation": f"{vendor} appears to request 100% advance payment.",
                "Review priority": "High",
                "Why it matters": (
                    "Review payment exposure, inspection rights, vendor "
                    "due diligence and contractual safeguards."
                )
            })
            continue

        if requested_terms:
            if not requested_profile["has_percentage_detail"] or not offered_profile["has_percentage_detail"]:
                observations.append({
                    "Area": "Payment terms — manual comparison",
                    "Observation": (
                        f"Payment terms for {vendor} could not be compared "
                        "reliably from percentage details alone. "
                        f"Requested: {requested_terms} Offered: {terms}"
                    ),
                    "Review priority": "Review",
                    "Why it matters": (
                        "Check the original RFQ and quotation; shorthand such "
                        "as '50-50' needs human interpretation."
                    )
                })
            elif offered_profile["advance_percent"] != requested_profile["advance_percent"] or offered_profile["percentages"] != requested_profile["percentages"]:
                observations.append({
                    "Area": "Payment structure difference",
                    "Observation": (
                        f"{vendor}'s stated payment percentages "
                        f"({offered_profile['percentages']}) differ from "
                        f"the requested percentages ({requested_profile['percentages']})."
                    ),
                    "Review priority": "High",
                    "Why it matters": (
                        "Confirm the advance amount and milestone-wise payment "
                        "allocation before accepting the quotation."
                    )
                })
            elif not payment_milestones_match(requested_terms, terms):
                observations.append({
                    "Area": "Payment milestone wording",
                    "Observation": (
                        f"{vendor}'s payment terms mention different explicit "
                        "milestones from those in the RFQ. "
                        f"Requested: {requested_terms} Offered: {terms}"
                    ),
                    "Review priority": "Review",
                    "Why it matters": (
                        "Compare the actual payment triggers in the original "
                        "RFQ and quotation; matching percentages alone do not "
                        "establish matching payment conditions."
                    )
                })
            elif requested_profile["mentions_inspection"] and not offered_profile["mentions_inspection"]:
                observations.append({
                    "Area": "Inspection condition",
                    "Observation": (
                        f"{vendor}'s terms do not explicitly mention the "
                        "inspection condition stated in the RFQ."
                    ),
                    "Review priority": "Review",
                    "Why it matters": (
                        "Confirm in writing whether the balance payment is "
                        "conditional on inspection and acceptance."
                    )
                })
            elif requested_profile["mentions_delivery"] and not offered_profile["mentions_delivery"] and offered_profile["credit_days"] is None:
                observations.append({
                    "Area": "Payment milestone wording",
                    "Observation": (
                        f"{vendor}'s terms do not clearly state when the "
                        "remaining payment becomes due."
                    ),
                    "Review priority": "Review",
                    "Why it matters": "Confirm the payment trigger in the purchase order.",
                })

    if required_days is None:
        observations.append({
            "Area": "Delivery requirement",
            "Observation": "Required delivery period could not be extracted.",
            "Review priority": "Review",
            "Why it matters": "Check the original RFQ before assessing delivery compliance."
        })

    if not requested_terms:
        observations.append({
            "Area": "Requested payment terms",
            "Observation": "Requested payment terms could not be extracted.",
            "Review priority": "Review",
            "Why it matters": "Check the original RFQ before assessing vendor payment terms."
        })

    return observations


def calculate_procurement_risk_score(observations):
    """Return a transparent heuristic score from rule-based review flags.

    High-priority flags add 30 points; Review flags add 10 points.
    The score is capped at 100 and is not a probability or financial loss estimate.
    """
    high_count = sum(1 for item in observations if item.get("Review priority") == "High")
    review_count = sum(1 for item in observations if item.get("Review priority") == "Review")
    score = min(100, high_count * 30 + review_count * 10)

    if score >= 50:
        level = "High"
        explanation = "Several significant issues or a combination of high-priority and review flags need attention before proceeding."
    elif score >= 20:
        level = "Medium"
        explanation = "Some commercial or delivery points need clarification before a decision."
    else:
        level = "Low"
        explanation = "Few rule-based flags were identified. This does not mean the procurement is fully verified or risk-free."

    return {
        "score": score,
        "level": level,
        "high_count": high_count,
        "review_count": review_count,
        "explanation": explanation,
    }


def generate_procurement_decision_report_pdf(
    extracted_information, vendor_quotations, risk_observations, risk_summary
):
    """Build a downloadable PDF summary from the current document analysis."""
    from io import BytesIO
    from reportlab.lib import colors
    from reportlab.lib.enums import TA_CENTER
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
    from reportlab.lib.units import mm
    from reportlab.platypus import (
        SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle, KeepTogether
    )

    buffer = BytesIO()
    document = SimpleDocTemplate(
        buffer, pagesize=A4,
        rightMargin=16 * mm, leftMargin=16 * mm,
        topMargin=16 * mm, bottomMargin=16 * mm
    )
    styles = getSampleStyleSheet()
    styles.add(ParagraphStyle(
        name="ReportTitle", parent=styles["Title"],
        alignment=TA_CENTER, textColor=colors.HexColor("#17365D"),
        spaceAfter=8
    ))
    styles.add(ParagraphStyle(
        name="SmallCell", parent=styles["BodyText"], fontSize=8,
        leading=10, spaceAfter=0
    ))
    styles.add(ParagraphStyle(
        name="SectionHeading", parent=styles["Heading2"],
        textColor=colors.HexColor("#17365D"), spaceBefore=10, spaceAfter=5
    ))

    def cell(value):
        safe = str(value if value not in (None, "") else "—")
        # Standard ReportLab fonts may not contain the rupee glyph; use INR in the PDF.
        safe = safe.replace("₹", "INR ")
        safe = safe.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
        return Paragraph(safe, styles["SmallCell"])

    story = [
        Paragraph("UrbanOps AI", styles["ReportTitle"]),
        Paragraph("Procurement Decision Review Report", styles["Heading1"]),
        Paragraph(
            "Generated from the uploaded procurement document. Monetary amounts are shown in INR. "
            "This report is a decision-support summary, not an approval or verification.",
            styles["BodyText"]
        ),
        Spacer(1, 8)
    ]

    story.append(Paragraph("1. Project and RFQ Information", styles["SectionHeading"]))
    if extracted_information:
        info_rows = [[cell("Field"), cell("Extracted value")]]
        info_rows.extend([[cell(k), cell(v)] for k, v in extracted_information.items()])
        info_table = Table(info_rows, colWidths=[55 * mm, 115 * mm], repeatRows=1)
        info_table.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#D9EAF7")),
            ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#B7C9D6")),
            ("VALIGN", (0, 0), (-1, -1), "TOP"),
            ("LEFTPADDING", (0, 0), (-1, -1), 5),
            ("RIGHTPADDING", (0, 0), (-1, -1), 5),
            ("TOPPADDING", (0, 0), (-1, -1), 4),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
        ]))
        story.append(info_table)
    else:
        story.append(Paragraph("No project or RFQ fields were extracted.", styles["BodyText"]))

    story.append(Paragraph("2. Vendor Quotation Comparison", styles["SectionHeading"]))
    if vendor_quotations:
        quote_rows = [[cell("Vendor"), cell("Amount (INR)"), cell("Delivery (days)"), cell("Payment terms")]]
        for item in vendor_quotations:
            quote_rows.append([
                cell(item.get("Vendor Name")),
                cell(f"INR {item.get('Quotation Amount (INR)', 0):,.2f}".rstrip("0").rstrip(".")),
                cell(item.get("Delivery Period (Days)")),
                cell(item.get("Payment Terms")),
            ])
        quote_table = Table(quote_rows, colWidths=[42 * mm, 30 * mm, 28 * mm, 70 * mm], repeatRows=1)
        quote_table.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#D9EAF7")),
            ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#B7C9D6")),
            ("VALIGN", (0, 0), (-1, -1), "TOP"),
            ("LEFTPADDING", (0, 0), (-1, -1), 4),
            ("RIGHTPADDING", (0, 0), (-1, -1), 4),
            ("TOPPADDING", (0, 0), (-1, -1), 4),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
        ]))
        story.append(quote_table)
    else:
        story.append(Paragraph("No vendor quotations were extracted.", styles["BodyText"]))

    story.append(Paragraph("3. Procurement Risk Summary", styles["SectionHeading"]))
    score_text = (
        f"Risk score: {risk_summary.get('score', 0)}/100 | "
        f"Overall risk level: {risk_summary.get('level', 'Not assessed')} | "
        f"High-priority flags: {risk_summary.get('high_count', 0)} | "
        f"Review flags: {risk_summary.get('review_count', 0)}"
    )
    story.append(Paragraph(score_text, styles["BodyText"]))
    story.append(Spacer(1, 4))
    story.append(Paragraph(risk_summary.get("explanation", ""), styles["BodyText"]))

    story.append(Paragraph("4. Findings Requiring Review", styles["SectionHeading"]))
    if risk_observations:
        finding_rows = [[cell("Area"), cell("Observation"), cell("Priority"), cell("Why it matters")]]
        for item in risk_observations:
            finding_rows.append([
                cell(item.get("Area")), cell(item.get("Observation")),
                cell(item.get("Review priority")), cell(item.get("Why it matters"))
            ])
        finding_table = Table(
            finding_rows, colWidths=[30 * mm, 58 * mm, 20 * mm, 62 * mm], repeatRows=1
        )
        finding_table.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#D9EAF7")),
            ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#B7C9D6")),
            ("VALIGN", (0, 0), (-1, -1), "TOP"),
            ("LEFTPADDING", (0, 0), (-1, -1), 4),
            ("RIGHTPADDING", (0, 0), (-1, -1), 4),
            ("TOPPADDING", (0, 0), (-1, -1), 4),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
        ]))
        story.append(finding_table)
    else:
        story.append(Paragraph("No rule-based review flags were generated.", styles["BodyText"]))

    story.extend([
        Spacer(1, 12),
        Paragraph("Important limitations", styles["SectionHeading"]),
        Paragraph(
            "The risk score is a transparent rule-based indicator, not a probability of loss, "
            "credit rating, legal opinion or automated procurement approval. Extraction may "
            "contain errors. Verify original quotations, quantities, taxes, specifications, "
            "vendor credentials, delivery feasibility, inspection requirements and contract "
            "terms before making a procurement decision.",
            styles["BodyText"]
        )
    ])

    document.build(story)
    return buffer.getvalue()


def generate_ai_procurement_report_pdf(rfq_id, question, source_context, answer):
    """Create a PDF containing the live RFQ context and Gemini analysis."""
    from io import BytesIO
    from xml.sax.saxutils import escape
    from reportlab.lib import colors
    from reportlab.lib.enums import TA_CENTER
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
    from reportlab.lib.units import mm
    from reportlab.platypus import (
        SimpleDocTemplate, Paragraph, Spacer, Preformatted
    )

    buffer = BytesIO()
    document = SimpleDocTemplate(
        buffer, pagesize=A4,
        rightMargin=18 * mm, leftMargin=18 * mm,
        topMargin=16 * mm, bottomMargin=16 * mm
    )

    styles = getSampleStyleSheet()
    styles.add(ParagraphStyle(
        name="AIReportTitle", parent=styles["Title"],
        alignment=TA_CENTER, textColor=colors.HexColor("#17365D"),
        spaceAfter=8
    ))
    styles.add(ParagraphStyle(
        name="AISection", parent=styles["Heading2"],
        textColor=colors.HexColor("#17365D"),
        spaceBefore=10, spaceAfter=5
    ))
    styles.add(ParagraphStyle(
        name="AIBody", parent=styles["BodyText"],
        leading=13, spaceAfter=5
    ))
    styles.add(ParagraphStyle(
        name="AIContext", parent=styles["Code"],
        fontName="Courier", fontSize=7, leading=9,
        backColor=colors.HexColor("#F2F4F7"),
        borderPadding=6, spaceAfter=6
    ))

    story = [
        Paragraph("UrbanOps AI", styles["AIReportTitle"]),
        Paragraph("AI Procurement Decision Report", styles["Heading1"]),
        Paragraph(
            f"RFQ ID: {int(rfq_id)}",
            styles["AIBody"]
        ),
        Paragraph(
            "This report combines the selected RFQ's database context "
            "with an AI-generated analysis. It is decision support only, "
            "not procurement approval or independent vendor verification.",
            styles["AIBody"]
        ),
        Spacer(1, 6),
        Paragraph("1. Management Question", styles["AISection"]),
        Paragraph(escape(question).replace("\n", "<br/>"), styles["AIBody"]),
        Paragraph("2. Source Data Retrieved from UrbanOps AI", styles["AISection"]),
        Preformatted(source_context, styles["AIContext"]),
        Paragraph("3. Gemini AI Analysis", styles["AISection"]),
    ]

    # Preserve the AI response as readable text without interpreting
    # model-generated Markdown as ReportLab markup.
    for line in answer.splitlines():
        cleaned = line.strip()
        if not cleaned:
            story.append(Spacer(1, 4))
        elif cleaned.startswith("#"):
            heading = cleaned.lstrip("# ").strip()
            story.append(Paragraph(escape(heading), styles["AISection"]))
        else:
            story.append(
                Paragraph(escape(cleaned).replace("  ", " ").replace("\t", "    "),
                          styles["AIBody"])
            )

    story.extend([
        Spacer(1, 10),
        Paragraph("4. Important Limitations", styles["AISection"]),
        Paragraph(
            "AI-generated content may contain errors. Confirm the original "
            "RFQ, quotations, vendor credentials, payment conditions, "
            "delivery commitments and applicable approvals before acting. "
            "Source labels in the AI response refer to the supplied database "
            "context; they are not hyperlinks or independent audit evidence.",
            styles["AIBody"]
        )
    ])

    document.build(story)
    return buffer.getvalue()



# DATABASE FUNCTIONS
# ---------------------------------
def get_connection():
    connection = sqlite3.connect(DB_PATH)
    connection.execute("PRAGMA foreign_keys = ON")
    return connection

def load_projects():
    connection = get_connection()

    df = pd.read_sql_query(
        "SELECT * FROM projects ORDER BY project_id DESC",
        connection
    )

    connection.close()
    return df


def add_project(
    project_name,
    location,
    project_type,
    approved_budget,
    status,
    start_date,
    end_date
):
    connection = get_connection()

    connection.execute(
        """
        INSERT INTO projects (
            project_name,
            location,
            project_type,
            approved_budget,
            status,
            start_date,
            end_date
        )
        VALUES (?, ?, ?, ?, ?, ?, ?)
        """,
        (
            project_name,
            location,
            project_type,
            approved_budget,
            status,
            str(start_date),
            str(end_date)
        )
    )

    connection.commit()
    connection.close()


def delete_project(project_id):
    connection = get_connection()

    try:
        connection.execute(
            "DELETE FROM projects WHERE project_id = ?",
            (project_id,)
        )

        connection.commit()
        return True

    except sqlite3.IntegrityError:
        connection.rollback()
        return False

    finally:
        connection.close()
def load_sites():
    connection = get_connection()

    df = pd.read_sql_query(
        """
        SELECT
            sites.*,
            projects.project_name
        FROM sites
        JOIN projects
        ON sites.project_id = projects.project_id
        ORDER BY sites.site_id DESC
        """,
        connection
    )

    connection.close()
    return df


def add_site(project_id, site_name, address, site_manager,
             status, start_date, expected_end_date):

    connection = get_connection()

    connection.execute(
        """
        INSERT INTO sites (
            project_id, site_name, address, site_manager,
            status, start_date, expected_end_date
        )
        VALUES (?, ?, ?, ?, ?, ?, ?)
        """,
        (
            project_id, site_name, address, site_manager,
            status, str(start_date), str(expected_end_date)
        )
    )

    connection.commit()
    connection.close()

def load_site_logs():
    connection = get_connection()

    df = pd.read_sql_query(
        """
        SELECT
            site_logs.*,
            sites.site_name,
            projects.project_name
        FROM site_logs
        JOIN sites ON site_logs.site_id = sites.site_id
        JOIN projects ON sites.project_id = projects.project_id
        ORDER BY site_logs.log_date DESC, site_logs.log_id DESC
        """,
        connection
    )

    connection.close()
    return df


def add_site_log(
    site_id,
    log_date,
    activity,
    workers,
    planned_progress,
    actual_progress,
    delay_days,
    safety_observation
):
    connection = get_connection()

    connection.execute(
        """
        INSERT INTO site_logs (
            site_id,
            log_date,
            activity,
            workers,
            planned_progress,
            actual_progress,
            delay_days,
            safety_observation
        )
        VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            site_id,
            str(log_date),
            activity,
            workers,
            planned_progress,
            actual_progress,
            delay_days,
            safety_observation
        )
    )

    connection.commit()
    connection.close()

def load_vendors():
    connection = get_connection()

    df = pd.read_sql_query(
        "SELECT * FROM vendors ORDER BY vendor_id DESC",
        connection
    )

    connection.close()
    return df


def add_vendor(
    vendor_name,
    category,
    location,
    rating,
    contact_email,
    status
):
    connection = get_connection()

    connection.execute(
        """
        INSERT INTO vendors (
            vendor_name,
            category,
            location,
            rating,
            contact_email,
            status
        )
        VALUES (?, ?, ?, ?, ?, ?)
        """,
        (
            vendor_name,
            category,
            location,
            rating,
            contact_email,
            status
        )
    )

    connection.commit()
    connection.close()

def load_rfqs():
    connection = get_connection()

    df = pd.read_sql_query(
        """
        SELECT
            rfqs.*,
            projects.project_name
        FROM rfqs
        JOIN projects
        ON rfqs.project_id = projects.project_id
        ORDER BY rfqs.rfq_id DESC
        """,
        connection
    )

    connection.close()
    return df


def add_rfq(project_id, description, request_date, status):

    connection = get_connection()

    connection.execute(
        """
        INSERT INTO rfqs (
            project_id,
            description,
            request_date,
            status
        )
        VALUES (?, ?, ?, ?)
        """,
        (
            project_id,
            description,
            str(request_date),
            status
        )
    )

    connection.commit()
    connection.close()


def load_quotations():
    connection = get_connection()

    df = pd.read_sql_query(
        """
        SELECT
            quotations.*,
            rfqs.description AS rfq_description,
            vendors.vendor_name,
            vendors.rating AS vendor_rating,
            vendors.rating_verification
        FROM quotations
        JOIN rfqs
            ON quotations.rfq_id = rfqs.rfq_id
        JOIN vendors
            ON quotations.vendor_id = vendors.vendor_id
        ORDER BY quotations.quotation_id DESC
        """,
        connection
    )

    connection.close()
    return df


def add_quotation(
    rfq_id,
    vendor_id,
    total_amount,
    delivery_days,
    payment_terms
):
    connection = get_connection()

    connection.execute(
        """
        INSERT INTO quotations (
            rfq_id,
            vendor_id,
            total_amount,
            delivery_days,
            payment_terms
        )
        VALUES (?, ?, ?, ?, ?)
        """,
        (
            rfq_id,
            vendor_id,
            total_amount,
            delivery_days,
            payment_terms
        )
    )

    connection.commit()
    connection.close()
def save_extracted_quotation(
    rfq_id,
    vendor_id,
    total_amount,
    delivery_days,
    payment_terms
):

    connection = get_connection()

    existing = connection.execute(
        """
        SELECT quotation_id
        FROM quotations
        WHERE rfq_id = ?
        AND vendor_id = ?
        """,
        (rfq_id, vendor_id)
    ).fetchone()

    if existing:
        connection.close()
        return False

    connection.execute(
        """
        INSERT INTO quotations (
            rfq_id,
            vendor_id,
            total_amount,
            delivery_days,
            payment_terms
        )
        VALUES (?, ?, ?, ?, ?)
        """,
        (
            rfq_id,
            vendor_id,
            total_amount,
            delivery_days,
            payment_terms
        )
    )

    connection.commit()
    connection.close()

    return True
# ---------------------------------
# APPLICATION HEADER
# ---------------------------------

st.title("🏗️ UrbanOps AI")
st.subheader(
    "Urban Development, Real Estate & Site Operations Intelligence"
)

st.caption(
    "A project management and procurement intelligence platform."
)

st.divider()


# ---------------------------------
# SIDEBAR NAVIGATION
# ---------------------------------

st.sidebar.title("UrbanOps Navigation")

page = st.sidebar.radio(
    "Choose a section",
    [
        "Dashboard",
        "Register Project",
        "Project Records",
        "Register Site",
        "Site Records",
        "Site Activity",
        "Progress Dashboard",
        "Register Vendor",
        "Vendor Records",
        "Create RFQ",
        "RFQ Records",
        "Enter Vendor Quotation",
        "Quotation Records",
        "Quotation Comparison",
        "Procurement Insights",
        "Procurement Recommendation",
        "Procurement AI Assistant",
        "Document Intelligence"
    ]
)


# ---------------------------------
# LOAD PROJECT DATA
# ---------------------------------

projects = load_projects()


# ---------------------------------
# DASHBOARD
# ---------------------------------

if page == "Dashboard":

    st.header("Management Dashboard")

    total_projects = len(projects)

    total_budget = (
        projects["approved_budget"].sum()
        if not projects.empty else 0
    )

    active_projects = (
        len(projects[projects["status"] == "In Progress"])
        if not projects.empty else 0
    )

    planning_projects = (
        len(projects[projects["status"] == "Planning"])
        if not projects.empty else 0
    )

    col1, col2, col3, col4 = st.columns(4)

    col1.metric("Total Projects", total_projects)

    col2.metric(
        "Total Approved Budget",
        f"₹{total_budget:,.0f}"
    )

    col3.metric("In Progress", active_projects)

    col4.metric("In Planning", planning_projects)

    st.divider()

    if not projects.empty:

        st.subheader("Project Budget Overview")

        chart = px.bar(
            projects,
            x="project_name",
            y="approved_budget",
            color="status",
            title="Approved Budget by Project",
            labels={
                "project_name": "Project",
                "approved_budget": "Budget (₹)"
            }
        )

        st.plotly_chart(chart, use_container_width=True)

        st.subheader("Recent Projects")

        st.dataframe(
            projects[
                [
                    "project_name",
                    "location",
                    "project_type",
                    "approved_budget",
                    "status"
                ]
            ],
            use_container_width=True,
            hide_index=True
        )

    else:
        st.info(
            "No projects registered yet. "
            "Go to Register Project to add your first project."
        )


# ---------------------------------
# REGISTER PROJECT
# ---------------------------------

elif page == "Register Project":

    st.header("Register a New Project")

    with st.form("project_registration"):

        project_name = st.text_input(
            "Project Name",
            placeholder="Example: Pune Smart Infrastructure Project"
        )

        location = st.text_input(
            "Project Location",
            placeholder="Example: Pune, Maharashtra"
        )

        project_type = st.selectbox(
            "Project Type",
            [
                "Urban Infrastructure",
                "Residential Development",
                "Commercial Development",
                "Road Development",
                "Water Management",
                "Public Facilities",
                "Other"
            ]
        )

        approved_budget = st.number_input(
            "Approved Budget (₹)",
            min_value=1.0,
            value=1000000.0,
            step=100000.0
        )

        status = st.selectbox(
            "Project Status",
            [
                "Planning",
                "In Progress",
                "On Hold",
                "Completed"
            ]
        )

        start_date = st.date_input("Project Start Date")

        end_date = st.date_input("Expected End Date")

        submitted = st.form_submit_button(
            "Save Project",
            use_container_width=True
        )

        if submitted:

            if not project_name.strip():
                st.error("Please enter a project name.")

            elif not location.strip():
                st.error("Please enter the project location.")

            elif approved_budget <= 0:
                st.error("Project budget must be greater than zero.")

            elif end_date < start_date:
                st.error(
                    "Expected end date cannot be earlier "
                    "than the start date."
                )

            else:
                connection = get_connection()

                try:
                    existing_project = connection.execute(
                        """
                        SELECT project_id
                        FROM projects
                        WHERE LOWER(TRIM(project_name)) = LOWER(TRIM(?))
                        AND LOWER(TRIM(location)) = LOWER(TRIM(?))
                        """,
                        (project_name.strip(), location.strip())
                    ).fetchone()

                finally:
                    connection.close()

                if existing_project:
                    st.warning(
                        "A project with this name and location "
                        "already exists. Please check Project Records."
                    )

                else:
                    add_project(
                        project_name.strip(),
                        location.strip(),
                        project_type,
                        approved_budget,
                        status,
                        start_date,
                        end_date
                    )

                    st.success(
                        f"Project '{project_name.strip()}' "
                        "registered successfully!"
                    )

# ---------------------------------
# PROJECT RECORDS
# ---------------------------------
elif page == "Project Records":
    st.header("All Registered Projects")

    if projects.empty:
        st.info("No project records are available yet.")
    else:
        st.dataframe(projects, use_container_width=True, hide_index=True)
        st.caption(f"Total records: {len(projects)}")

        st.divider()
        st.subheader("Delete a Project")

        project_options = projects["project_id"].tolist()

        selected_id = st.selectbox(
            "Select the project to delete",
            project_options,
            format_func=lambda x: (
                f"ID {x} - "
                f"{projects.loc[projects['project_id'] == x, 'project_name'].iloc[0]}"
            )
        )

        confirm_delete = st.checkbox(
            "I confirm that I want to delete this project."
        )

        if st.button("Delete Selected Project", type="primary"):
            if confirm_delete:
                deleted = delete_project(selected_id)

                if deleted:
                    st.success(
                        f"Project ID {selected_id} deleted successfully."
                    )
                    st.rerun()
                else:
                    st.error(
                        "This project has linked sites or RFQs. "
                        "Deletion was blocked to protect related records. "
                        "No data was deleted."
                    )
            else:
                st.warning("Please confirm before deleting.")

# ---------------------------------
# REGISTER SITE
# ---------------------------------

elif page == "Register Site":

    st.header("Register a New Site")

    if projects.empty:
        st.warning("Please register a project before adding a site.")

    else:
        project_options = projects["project_id"].tolist()

        with st.form("site_registration"):

            selected_project = st.selectbox(
                "Select Project",
                project_options,
                format_func=lambda x: (
                    f"{x} - "
                    f"{projects.loc[projects['project_id'] == x, 'project_name'].iloc[0]}"
                )
            )

            site_name = st.text_input(
                "Site Name",
                placeholder="Example: Pune Phase 1 Construction Site"
            )

            address = st.text_area("Site Address")

            site_manager = st.text_input("Site Manager")

            status = st.selectbox(
                "Site Status",
                ["Planning", "Active", "On Hold", "Completed"]
            )

            start_date = st.date_input("Site Start Date")

            expected_end_date = st.date_input(
                "Expected Completion Date"
            )

            submitted = st.form_submit_button(
                "Save Site",
                use_container_width=True
            )

            if submitted:

                if not site_name.strip():
                    st.error("Please enter a site name.")

                elif not address.strip():
                    st.error("Please enter the site address.")

                elif not site_manager.strip():
                    st.error("Please enter the site manager's name.")

                elif expected_end_date < start_date:
                    st.error(
                        "Completion date cannot be earlier "
                        "than start date."
                    )

                else:
                    connection = get_connection()

                    try:
                        existing_site = connection.execute(
                            """
                            SELECT site_id
                            FROM sites
                            WHERE project_id = ?
                            AND LOWER(TRIM(site_name)) = LOWER(TRIM(?))
                            """,
                            (selected_project, site_name.strip())
                        ).fetchone()

                    finally:
                        connection.close()

                    if existing_site:
                        st.warning(
                            "A site with this name already exists "
                            "under the selected project."
                        )

                    else:
                        add_site(
                            selected_project,
                            site_name.strip(),
                            address.strip(),
                            site_manager.strip(),
                            status,
                            start_date,
                            expected_end_date
                        )

                        st.success(
                            f"Site '{site_name.strip()}' "
                            "registered successfully!"
                        )



# ---------------------------------
# SITE RECORDS
# ---------------------------------

elif page == "Site Records":

    st.header("All Registered Sites")

    sites = load_sites()

    if sites.empty:
        st.info("No site records available yet.")

    else:
        st.subheader("Site Information")

        st.dataframe(
            sites[
                [
                    "site_id",
                    "project_name",
                    "site_name",
                    "address",
                    "site_manager",
                    "status",
                    "start_date",
                    "expected_end_date"
                ]
            ],
            use_container_width=True,
            hide_index=True
        )

        st.caption(f"Total registered sites: {len(sites)}")


# ---------------------------------
# SITE ACTIVITY
# ---------------------------------

elif page == "Site Activity":

    st.header("Site Activity & Progress Tracking")

    sites = load_sites()

    if sites.empty:
        st.warning("Please register a site before recording activities.")

    else:
        st.subheader("Record Daily Site Activity")

        with st.form("site_activity_form"):

            selected_site = st.selectbox(
                "Select Site",
                sites["site_id"].tolist(),
                format_func=lambda x: (
                    f"{x} - "
                    f"{sites.loc[sites['site_id'] == x, 'site_name'].iloc[0]}"
                )
            )

            log_date = st.date_input("Activity Date")

            activity = st.text_area(
                "Activity Description",
                placeholder="Example: Foundation excavation and concrete work"
            )

            workers = st.number_input(
                "Number of Workers",
                min_value=0,
                value=10,
                step=1
            )

            planned_progress = st.number_input(
                "Planned Progress (%)",
                min_value=0.0,
                max_value=100.0,
                value=50.0,
                step=5.0
            )

            actual_progress = st.number_input(
                "Actual Progress (%)",
                min_value=0.0,
                max_value=100.0,
                value=45.0,
                step=5.0
            )

            delay_days = st.number_input(
                "Delay (Days)",
                min_value=0,
                value=0,
                step=1
            )

            safety_observation = st.text_area(
                "Safety Observations",
                placeholder="Example: Safety helmets and reflective jackets verified."
            )

            submitted = st.form_submit_button(
                "Save Site Activity",
                use_container_width=True
            )

            if submitted:

                if not activity.strip():
                    st.error("Please enter an activity description.")

                else:
                    add_site_log(
                        selected_site,
                        log_date,
                        activity.strip(),
                        workers,
                        planned_progress,
                        actual_progress,
                        delay_days,
                        safety_observation.strip()
                    )

                    st.success("Site activity recorded successfully!")


# ---------------------------------
# PROGRESS DASHBOARD
# ---------------------------------

elif page == "Progress Dashboard":

    st.header("Site Progress Dashboard")

    logs = load_site_logs()

    if logs.empty:
        st.info("No site activity records available yet.")

    else:
        # Key performance indicators
        total_activities = len(logs)
        total_workers = logs["workers"].sum()
        avg_planned = logs["planned_progress"].mean()
        avg_actual = logs["actual_progress"].mean()
        total_delay = logs["delay_days"].sum()
        progress_gap = avg_planned - avg_actual

        col1, col2, col3 = st.columns(3)

        col1.metric("Activity Records", total_activities)
        col2.metric("Total Workers Recorded", int(total_workers))
        col3.metric("Total Delay", f"{int(total_delay)} days")

        col4, col5, col6 = st.columns(3)

        col4.metric("Average Planned Progress", f"{avg_planned:.1f}%")
        col5.metric("Average Actual Progress", f"{avg_actual:.1f}%")
        col6.metric(
            "Progress Gap",
            f"{progress_gap:.1f} percentage points",
            delta=f"{-progress_gap:.1f} pp",
            delta_color="inverse"
        )

        st.divider()

        # Planned vs actual chart
        st.subheader("Planned vs Actual Progress")

        chart_data = logs[
            ["site_name", "planned_progress", "actual_progress"]
        ].melt(
            id_vars="site_name",
            var_name="Progress Type",
            value_name="Progress (%)"
        )

        chart = px.bar(
            chart_data,
            x="site_name",
            y="Progress (%)",
            color="Progress Type",
            barmode="group",
            title="Planned vs Actual Site Progress"
        )

        st.plotly_chart(chart, use_container_width=True)

        st.divider()

        # Activity details
        st.subheader("Activity Details")

        st.dataframe(
            logs[
                [
                    "log_date",
                    "project_name",
                    "site_name",
                    "activity",
                    "workers",
                    "planned_progress",
                    "actual_progress",
                    "delay_days",
                    "safety_observation"
                ]
            ],
            use_container_width=True,
            hide_index=True
        )

        st.divider()

        # Safety observations
        st.subheader("Safety Observations")

        for _, record in logs.iterrows():
            if record["safety_observation"]:
                st.write(
                    f"**{record['site_name']}:** "
                    f"{record['safety_observation']}"
                )


# ---------------------------------
# REGISTER VENDOR
# ---------------------------------

elif page == "Register Vendor":

    st.header("Register a New Vendor")

    with st.form("vendor_registration"):

        vendor_name = st.text_input(
            "Vendor Name",
            placeholder="Example: ABC Construction Supplies"
        )

        category = st.selectbox(
            "Vendor Category",
            [
                "Construction Materials",
                "Electrical",
                "Plumbing",
                "Civil Works",
                "Equipment Rental",
                "Transportation",
                "Safety Equipment",
                "Other"
            ]
        )

        location = st.text_input(
            "Vendor Location",
            placeholder="Example: Pune, Maharashtra"
        )

        rating = st.slider(
            "Vendor Rating",
            min_value=0.0,
            max_value=5.0,
            value=3.0,
            step=0.5
        )

        contact_email = st.text_input(
            "Contact Email",
            placeholder="vendor@example.com"
        )

        status = st.selectbox(
            "Vendor Status",
            ["Active", "Inactive", "Under Review"]
        )

        submitted = st.form_submit_button(
            "Save Vendor",
            use_container_width=True
        )

        if submitted:

            if not vendor_name.strip():
                st.error("Please enter a vendor name.")

            elif not location.strip():
                st.error("Please enter the vendor location.")

            elif not contact_email.strip():
                st.error("Please enter a contact email.")

            elif not re.fullmatch(
                r"[^@\s]+@[^@\s]+\.[^@\s]+",
                contact_email.strip()
            ):
                st.error("Please enter a valid email address.")

            else:
                connection = get_connection()

                try:
                    existing_vendor = connection.execute(
                        """
                        SELECT vendor_id
                        FROM vendors
                        WHERE LOWER(TRIM(vendor_name)) =
                              LOWER(TRIM(?))
                        """,
                        (vendor_name.strip(),)
                    ).fetchone()

                finally:
                    connection.close()

                if existing_vendor:
                    st.warning(
                        "A vendor with this name already exists. "
                        "Please check Vendor Records."
                    )

                else:
                    add_vendor(
                        vendor_name.strip(),
                        category,
                        location.strip(),
                        rating,
                        contact_email.strip(),
                        status
                    )

                    st.success(
                        f"Vendor '{vendor_name.strip()}' "
                        "registered successfully!"
                    )

# ---------------------------------
# VENDOR RECORDS
# ---------------------------------

elif page == "Vendor Records":

    st.header("All Registered Vendors")

    vendors = load_vendors()

    if vendors.empty:
        st.info("No vendor records available yet.")

    else:
        st.subheader("Vendor Directory")

        st.dataframe(
            vendors[
                [
                    "vendor_id",
                    "vendor_name",
                    "category",
                    "location",
                    "rating",
                    "rating_verification",
                    "contact_email",
                    "status"
                ]
            ],
            use_container_width=True,
            hide_index=True
        )

        st.caption(f"Total registered vendors: {len(vendors)}")

        st.divider()
        st.subheader("Vendor Rating Verification")

        for _, vendor in vendors.iterrows():
            st.write(f"**{vendor['vendor_name']}**")

            current_status = vendor["rating_verification"]

            status_options = [
                "Pending Verification",
                "Verified",
                "Not Verified"
            ]

            selected_status = st.selectbox(
                f"Verification status for {vendor['vendor_name']}",
                status_options,
                index=status_options.index(current_status),
                key=f"verification_{vendor['vendor_id']}"
            )

            if st.button(
                f"Save status for {vendor['vendor_name']}",
                key=f"save_verification_{vendor['vendor_id']}"
            ):
                connection = get_connection()

                connection.execute(
                    """
                    UPDATE vendors
                    SET rating_verification = ?
                    WHERE vendor_id = ?
                    """,
                    (selected_status, int(vendor["vendor_id"]))
                )

                connection.commit()
                connection.close()

                st.success("Verification status updated.")
                st.rerun()



# ---------------------------------
# CREATE RFQ
# ---------------------------------

elif page == "Create RFQ":

    st.header("Create Request for Quotation (RFQ)")

    projects = load_projects()

    if projects.empty:
        st.warning("Please register a project before creating an RFQ.")

    else:
        with st.form("rfq_registration"):

            selected_project = st.selectbox(
                "Select Project",
                projects["project_id"].tolist(),
                format_func=lambda x: (
                    f"{x} - "
                    f"{projects.loc[projects['project_id'] == x, 'project_name'].iloc[0]}"
                )
            )

            description = st.text_area(
                "Material / Service Requirements",
                placeholder=(
                    "Example: Supply of 500 bags of cement "
                    "for foundation work"
                )
            )

            request_date = st.date_input("RFQ Request Date")

            status = st.selectbox(
                "RFQ Status",
                ["Open", "Under Evaluation", "Closed", "Awarded"]
            )

            submitted = st.form_submit_button(
                "Save RFQ",
                use_container_width=True
            )

            if submitted:

                if not description.strip():
                    st.error(
                        "Please enter the material or service requirements."
                    )

                elif request_date > date.today():
                    st.error(
                        "RFQ request date cannot be in the future."
                    )

                else:
                    connection = get_connection()

                    try:
                        existing_rfq = connection.execute(
                            """
                            SELECT rfq_id
                            FROM rfqs
                            WHERE project_id = ?
                            AND LOWER(TRIM(description)) = LOWER(TRIM(?))
                            """,
                            (selected_project, description.strip())
                        ).fetchone()

                    finally:
                        connection.close()

                    if existing_rfq:
                        st.warning(
                            "An RFQ with these requirements already exists "
                            "under the selected project."
                        )

                    else:
                        add_rfq(
                            selected_project,
                            description.strip(),
                            request_date,
                            status
                        )

                        st.success("RFQ created successfully!")


# ---------------------------------
# RFQ RECORDS
# ---------------------------------

elif page == "RFQ Records":

    st.header("All Requests for Quotation")

    rfqs = load_rfqs()

    if rfqs.empty:
        st.info("No RFQ records available yet.")

    else:
        st.subheader("Procurement Requests")

        st.dataframe(
            rfqs[
                [
                    "rfq_id",
                    "project_name",
                    "description",
                    "request_date",
                    "status"
                ]
            ],
            use_container_width=True,
            hide_index=True
        )

        st.caption(f"Total RFQs created: {len(rfqs)}")


# ---------------------------------
# ENTER VENDOR QUOTATION
# ---------------------------------

elif page == "Enter Vendor Quotation":

    st.header("Enter Vendor Quotation")

    rfqs = load_rfqs()
    vendors = load_vendors()

    if rfqs.empty:
        st.warning("Please create an RFQ first.")

    elif vendors.empty:
        st.warning("Please register a vendor first.")

    else:
        with st.form("quotation_entry"):

            selected_rfq = st.selectbox(
                "Select RFQ",
                rfqs["rfq_id"].tolist(),
                format_func=lambda x: (
                    f"RFQ {x} - "
                    f"{rfqs.loc[rfqs['rfq_id'] == x, 'description'].iloc[0]}"
                )
            )

            selected_vendor = st.selectbox(
                "Select Vendor",
                vendors["vendor_id"].tolist(),
                format_func=lambda x: (
                    f"{x} - "
                    f"{vendors.loc[vendors['vendor_id'] == x, 'vendor_name'].iloc[0]}"
                )
            )

            total_amount = st.number_input(
                "Total Quotation Amount (₹)",
                min_value=0.0,
                value=100000.0,
                step=5000.0
            )

            delivery_days = st.number_input(
                "Delivery Time (Days)",
                min_value=1,
                value=7,
                step=1
            )

            payment_terms = st.selectbox(
                "Payment Terms",
                [
                    "100% Advance",
                    "50% Advance, 50% on Delivery",
                    "30 Days Credit",
                    "45 Days Credit",
                    "60 Days Credit",
                    "Other"
                ]
            )

            submitted = st.form_submit_button(
                "Save Quotation",
                use_container_width=True
            )

            if submitted:

                if total_amount <= 0:
                    st.error(
                        "Quotation amount must be greater than zero."
                    )

                elif delivery_days <= 0:
                    st.error(
                        "Delivery time must be greater than zero days."
                    )

                elif not payment_terms:
                    st.error("Please select payment terms.")

                else:
                    connection = get_connection()

                    try:
                        existing_quotation = connection.execute(
                            """
                            SELECT quotation_id
                            FROM quotations
                            WHERE rfq_id = ?
                            AND vendor_id = ?
                            """,
                            (selected_rfq, selected_vendor)
                        ).fetchone()

                    finally:
                        connection.close()

                    if existing_quotation:
                        st.warning(
                            "This vendor has already submitted "
                            "a quotation for this RFQ."
                        )

                    else:
                        add_quotation(
                            selected_rfq,
                            selected_vendor,
                            total_amount,
                            delivery_days,
                            payment_terms
                        )

                        st.success(
                            "Vendor quotation saved successfully!"
                        )


# ---------------------------------
# QUOTATION RECORDS
# ---------------------------------

elif page == "Quotation Records":

    st.header("All Vendor Quotations")

    quotations = load_quotations()

    if quotations.empty:
        st.info("No vendor quotations available yet.")

    else:
        st.subheader("Quotation Directory")

        st.dataframe(
            quotations[
                [
                    "quotation_id",
                    "rfq_id",
                    "rfq_description",
                    "vendor_name",
                    "total_amount",
                    "delivery_days",
                    "payment_terms"
                ]
            ],
            use_container_width=True,
            hide_index=True
        )

        st.caption(
            f"Total quotations received: {len(quotations)}"
        )

elif page == "Quotation Comparison":
    st.header("Vendor Quotation Comparison")
    st.write("Compare vendor quotations for each Request for Quotation (RFQ).")

    quotations = load_quotations()

    if quotations.empty:
        st.info("No quotations available yet. Add vendor quotations first.")

    else:
        rfq_options = quotations[
            ["rfq_id", "rfq_description"]
        ].drop_duplicates()

        selected_rfq = st.selectbox(
            "Select an RFQ",
            options=rfq_options["rfq_id"].tolist(),
            format_func=lambda x: (
                f"RFQ {x} - "
                f"{rfq_options.loc[rfq_options['rfq_id'] == x, 'rfq_description'].iloc[0]}"
            )
        )

        comparison = quotations[
            quotations["rfq_id"] == selected_rfq
        ].copy()

        comparison = comparison.sort_values("total_amount")

        st.subheader("Quotation Summary")

        col1, col2, col3 = st.columns(3)

        with col1:
            st.metric(
                "Number of quotations",
                len(comparison)
            )

        with col2:
            st.metric(
                "Lowest quotation",
                f"₹{comparison['total_amount'].min():,.0f}"
            )

        with col3:
            st.metric(
                "Fastest delivery",
                f"{comparison['delivery_days'].min()} days"
            )

        st.subheader("Vendor Price Comparison")

        chart = px.bar(
            comparison,
            x="vendor_name",
            y="total_amount",
            color="vendor_name",
            title="Quotation Amount by Vendor",
            labels={
                "vendor_name": "Vendor",
                "total_amount": "Quotation Amount (₹)"
            }
        )

        st.plotly_chart(chart, use_container_width=True)

        st.subheader("Detailed Comparison")

        st.dataframe(
            comparison[
                [
                    "vendor_name",
                    "total_amount",
                    "delivery_days",
                    "payment_terms"
                ]
            ],
            use_container_width=True,
            hide_index=True
        )

        if len(comparison) == 1:
            st.info(
                "Only one quotation is available for this RFQ. "
                "Add more vendor quotations to compare competing offers."
            )
        else:
            st.success(
                "Quotations are sorted from lowest to highest price. "
                "Consider delivery time and payment terms before selecting a vendor."
            )

elif page == "Procurement Insights":

    st.header("Procurement Insights Dashboard")
    st.write("Analyse vendor quotations and procurement opportunities.")

    quotations = load_quotations()

    if quotations.empty:
        st.info("No quotations available. Add quotations to view insights.")

    else:
        total_value = quotations["total_amount"].sum()
        average_value = quotations["total_amount"].mean()
        lowest_value = quotations["total_amount"].min()
        highest_value = quotations["total_amount"].max()

        col1, col2 = st.columns(2)
        col3, col4 = st.columns(2)

        with col1:
            st.metric("Total Quotation Value", f"₹{total_value:,.0f}")

        with col2:
            st.metric("Average Quotation", f"₹{average_value:,.0f}")

        with col3:
            st.metric("Lowest Quotation", f"₹{lowest_value:,.0f}")

        with col4:
            st.metric("Highest Quotation", f"₹{highest_value:,.0f}")

        st.divider()

        st.subheader("Vendor-wise Procurement Analysis")

        vendor_summary = (
            quotations.groupby("vendor_name", as_index=False)
            .agg(
                quotation_count=("quotation_id", "count"),
                total_quoted=("total_amount", "sum"),
                average_quoted=("total_amount", "mean")
            )
            .sort_values("total_quoted", ascending=False)
        )

        chart = px.bar(
            vendor_summary,
            x="vendor_name",
            y="total_quoted",
            color="vendor_name",
            title="Total Quotation Value by Vendor",
            labels={
                "vendor_name": "Vendor",
                "total_quoted": "Total Quotation Value (₹)"
            }
        )

        st.plotly_chart(chart, use_container_width=True)

        st.subheader("Vendor Summary")

        st.dataframe(
            vendor_summary,
            use_container_width=True,
            hide_index=True
        )

        st.divider()

        st.subheader("Price Difference Analysis")

        price_difference = highest_value - lowest_value

        st.metric(
            "Difference Between Highest and Lowest Quotations",
            f"₹{price_difference:,.0f}"
        )

        st.caption(
            "This is a comparison of submitted quotation amounts, "
            "not confirmed savings. Quotations may differ in scope, "
            "quality, delivery and payment terms."
        )


elif page == "Procurement Recommendation":

    st.header("Procurement Recommendation Engine")
    st.write(
        "Rank vendor quotations using price, delivery speed "
        "and vendor ratings."
    )

    quotations = load_quotations()

    if quotations.empty:
        st.info("Add vendor quotations before generating recommendations.")

    else:
        rfq_options = quotations[
            ["rfq_id", "rfq_description"]
        ].drop_duplicates()

        selected_rfq = st.selectbox(
            "Select an RFQ",
            options=rfq_options["rfq_id"].tolist(),
            format_func=lambda x: (
                f"RFQ {x} - "
                f"{rfq_options.loc[rfq_options['rfq_id'] == x, 'rfq_description'].iloc[0]}"
            )
        )

        comparison = quotations[
            quotations["rfq_id"] == selected_rfq
        ].copy()

        st.subheader("Set Evaluation Priorities")
        st.write("Adjust the importance of each factor.")

        col1, col2, col3 = st.columns(3)

        with col1:
            price_weight = st.slider("Price importance", 0, 100, 50)

        with col2:
            delivery_weight = st.slider("Delivery importance", 0, 100, 30)

        with col3:
            rating_weight = st.slider(
                "Vendor rating importance", 0, 100, 20
            )

        demo_mode = st.checkbox(
            "Use Synthetic Demo Mode (fictional vendor ratings)",
            value=False,
            help=(
                "Allows recommendations using fictional sample ratings. "
                "This does not verify real vendor ratings."
            )
        )
        total_weight = price_weight + delivery_weight + rating_weight

        if total_weight == 0:
            st.warning("Please assign importance to at least one factor.")

        else:
            # Validate quotation amounts and delivery periods.
            invalid_quotes = (
                comparison["total_amount"].isna()
                | (comparison["total_amount"] <= 0)
                | comparison["delivery_days"].isna()
                | (comparison["delivery_days"] <= 0)
                )

            if invalid_quotes.any():
                st.error(
                    "Some quotations have invalid prices or delivery periods. "
                    "Correct these records before generating recommendations."
                )

            else:
                                # Validate vendor ratings.
                comparison["vendor_rating"] = pd.to_numeric(
                    comparison["vendor_rating"],
                    errors="coerce"
                )

                invalid_ratings = (
                    comparison["vendor_rating"].isna()
                    | ~comparison["vendor_rating"].between(0, 5)
                )

                unverified_ratings = (
                    comparison["rating_verification"] != "Verified"
                )

                blocking_ratings = invalid_ratings | (
                    unverified_ratings & (not demo_mode)
                )

                if blocking_ratings.any():

                    if demo_mode:
                        st.warning(
                            "Some vendor ratings are missing or invalid. "
                            "Demo Mode cannot bypass invalid ratings."
                        )
                    else:
                        st.warning(
                            "Some vendors have missing, invalid, or "
                            "unverified ratings. A reliable recommendation "
                            "cannot be generated yet."
                        )

                    st.dataframe(
                        comparison.loc[
                            blocking_ratings,
                            [
                                "vendor_name",
                                "vendor_rating",
                                "rating_verification"
                            ]
                        ],
                        use_container_width=True,
                        hide_index=True
                    )

                else:
                    if demo_mode:
                        st.warning(
                            "DEMO MODE: Recommendations use fictional "
                            "sample vendor ratings. These ratings are "
                            "not independently verified."
                        )

                    # Calculate individual performance scores.
                    lowest_price = comparison["total_amount"].min()
                    fastest_delivery = comparison["delivery_days"].min()

                    comparison["price_score"] = (
                        lowest_price / comparison["total_amount"] * 100
                    )

                    comparison["delivery_score"] = (
                        fastest_delivery / comparison["delivery_days"] * 100
                    )

                    comparison["rating_score"] = (
                        comparison["vendor_rating"] / 5 * 100
                    )

                    # Calculate weighted overall score.
                    comparison["recommendation_score"] = (
                        comparison["price_score"] * price_weight
                        + comparison["delivery_score"] * delivery_weight
                        + comparison["rating_score"] * rating_weight
                    ) / total_weight

                    comparison = comparison.sort_values(
                        "recommendation_score",
                        ascending=False
                    )

                    st.divider()
                    st.subheader("Vendor Recommendation Ranking")

                    winner = comparison.iloc[0]

                    st.success(
                        f"Highest-ranked vendor: {winner['vendor_name']} "
                        f"with a score of "
                        f"{winner['recommendation_score']:.1f}/100"
                    )

                    st.subheader("Why Is This Vendor Ranked First?")

                    st.write(
                        f"**{winner['vendor_name']}** achieved the highest "
                        f"weighted score of "
                        f"{winner['recommendation_score']:.1f}/100."
                    )

                    col1, col2, col3 = st.columns(3)

                    with col1:
                        st.metric(
                            "Quotation Amount",
                            f"₹{winner['total_amount']:,.0f}"
                        )

                    with col2:
                        st.metric(
                            "Delivery Time",
                            f"{int(winner['delivery_days'])} days"
                        )

                    with col3:
                        st.metric(
                            "Vendor Rating",
                            f"{winner['vendor_rating']:.1f}/5"
                        )

                    st.markdown("**Evaluation breakdown**")

                    st.write(
                        f"- Price performance: {winner['price_score']:.1f}/100"
                    )
                    st.write(
                        f"- Delivery performance: {winner['delivery_score']:.1f}/100"
                    )
                    st.write(
                        f"- Vendor rating performance: {winner['rating_score']:.1f}/100"
                    )

                    if len(comparison) > 1:
                        runner_up = comparison.iloc[1]

                        st.markdown(
                            "**Comparison with the second-ranked vendor**"
                        )

                        price_difference = (
                            winner["total_amount"] - runner_up["total_amount"]
                        )

                        delivery_difference = (
                            winner["delivery_days"] - runner_up["delivery_days"]
                        )

                        st.write(
                            f"- Price difference: ₹{abs(price_difference):,.0f} "
                            f"({'more expensive' if price_difference > 0 else 'cheaper' if price_difference < 0 else 'the same price'})."
                        )

                        st.write(
                            f"- Delivery difference: "
                            f"{abs(int(delivery_difference))} days "
                            f"({'slower' if delivery_difference > 0 else 'faster' if delivery_difference < 0 else 'the same delivery time'})."
                        )

                        st.write(
                            f"- Score advantage: "
                            f"{winner['recommendation_score'] - runner_up['recommendation_score']:.1f} points."
                        )

                    st.dataframe(
                        comparison[
                            [
                                "vendor_name",
                                "total_amount",
                                "delivery_days",
                                "vendor_rating",
                                "price_score",
                                "delivery_score",
                                "rating_score",
                                "recommendation_score"
                            ]
                        ].round(2),
                        use_container_width=True,
                        hide_index=True
                    )

                    st.subheader("Overall Vendor Scores")

                    chart = px.bar(
                        comparison,
                        x="vendor_name",
                        y="recommendation_score",
                        color="vendor_name",
                        title="Weighted Vendor Recommendation Score",
                        labels={
                            "vendor_name": "Vendor",
                            "recommendation_score": "Score (out of 100)"
                        }
                    )

                    st.plotly_chart(
                        chart,
                        use_container_width=True
                    )

                    st.info(
                        "The ranking is a decision-support tool, not an "
                        "automatic vendor selection. Verify quality, scope, "
                        "eligibility and payment terms before making a "
                        "procurement decision."
                    )


# ---------------------------------
# DOCUMENT INTELLIGENCE
# ---------------------------------


# ---------------------------------
# PROCUREMENT AI ASSISTANT
# ---------------------------------

elif page == "Procurement AI Assistant":

    st.header("Procurement AI Assistant")
    st.write(
        "Ask questions about vendor quotations using information "
        "retrieved from the UrbanOps AI database."
    )

    try:
        rfqs = get_available_rfqs()

        if not rfqs:
            st.info("No RFQs are available. Create an RFQ first.")
        else:
            rfq_options = {
                f"RFQ {item['rfq_id']} - {item['description']} "
                f"({item['project_name']})": item["rfq_id"]
                for item in rfqs
            }

            selected_label = st.selectbox(
                "Select a Request for Quotation",
                list(rfq_options.keys())
            )
            selected_rfq_id = rfq_options[selected_label]

            question = st.text_area(
                "Ask a procurement question",
                placeholder=(
                    "Example: Which vendor has the lowest quotation, "
                    "and what payment or verification issues should "
                    "management review?"
                ),
                height=100
            )

            with st.expander("View database information supplied to the AI"):
                source_context = get_rfq_context(selected_rfq_id)
                st.text(source_context)

            if st.button("Ask Procurement AI", type="primary"):
                if not question.strip():
                    st.warning("Please enter a question.")
                else:
                    try:
                        api_key = st.secrets["GEMINI_API_KEY"]
                        source_context = get_rfq_context(selected_rfq_id)

                        with st.spinner("Reviewing live procurement records..."):
                            answer = generate_procurement_answer(
                                question,
                                source_context,
                                api_key
                            )

                        if not answer or not answer.strip():
                            raise RuntimeError("Gemini returned an empty response.")

                    except KeyError:
                        st.error(
                            "GEMINI_API_KEY was not found. Check "
                            ".streamlit/secrets.toml and restart the app."
                        )
                    except Exception as error:
                        st.error(f"AI analysis was not completed: {error}")
                    else:
                        validation = validate_quotation_references(
                            answer, source_context
                        )
                        if validation["valid"]:
                            st.success(validation["message"])
                        else:
                            st.warning(validation["message"])

                        fact_results = verify_quotation_facts(
                            answer, source_context
                        )
                        st.subheader("Quotation Fact Verification")
                        st.dataframe(
                            pd.DataFrame(fact_results),
                            use_container_width=True,
                            hide_index=True
                        )
                        if fact_results and all(
                            result.get("overall_match") is True
                            for result in fact_results
                        ):
                            st.success(
                                "All structured quotation records match the database."
                            )
                        else:
                            st.warning(
                                "Quotation verification requires review."
                            )

                        narrative_results = verify_narrative_claims(
                            answer, source_context
                        )
                        st.subheader("Narrative Claim Verification")
                        st.dataframe(
                            pd.DataFrame(narrative_results),
                            use_container_width=True,
                            hide_index=True
                        )
                        if narrative_results and all(
                            result.get("passed") is True
                            for result in narrative_results
                        ):
                            st.success(
                                "All detected narrative claims passed the heuristic checks."
                            )
                        else:
                            st.warning(
                                "Some narrative claims were not verified. "
                                "These checks are heuristic and do not prove the entire answer is correct."
                            )

                        numerical_results = verify_numerical_claims(
                            answer, source_context
                        )
                        st.subheader("Numerical Claim Verification")
                        st.dataframe(
                            pd.DataFrame(numerical_results),
                            use_container_width=True,
                            hide_index=True
                        )
                        if numerical_results and all(
                            result.get("passed") is True
                            for result in numerical_results
                        ):
                            st.success(
                                "All detected numerical claims passed the checks."
                            )
                        else:
                            st.warning(
                                "Some numerical claims were not verified."
                            )

                        st.subheader("AI Assistant Response")
                        st.markdown(answer)
                        st.caption(
                            "AI-generated decision support based on the "
                            "selected RFQ's database records. Verify source "
                            "documents and vendor credentials before acting."
                        )

                        try:
                            report_pdf = generate_ai_procurement_report_pdf(
                                selected_rfq_id,
                                question,
                                source_context,
                                answer
                            )
                            st.download_button(
                                "Download AI Procurement Decision Report (PDF)",
                                data=report_pdf,
                                file_name=f"urbanops_ai_procurement_rfq_{selected_rfq_id}.pdf",
                                mime="application/pdf",
                                use_container_width=True
                            )
                        except ImportError:
                            st.warning(
                                "PDF generation requires ReportLab. "
                                "Install it in your UrbanOps virtual environment "
                                "with: pip install reportlab"
                            )
                        except Exception as report_error:
                            st.error(
                                f"Could not generate the AI PDF report: {report_error}"
                            )

    except Exception as error:
        st.error(f"Could not retrieve procurement records: {error}")


elif page == "Document Intelligence":

    st.header("AI Document Intelligence")

    st.write(
        "Upload project and procurement PDF documents "
        "to extract and review their text."
    )

    uploaded_file = st.file_uploader(
        "Upload a PDF document",
        type=["pdf"]
    )

    if uploaded_file is not None:

        from pypdf import PdfReader
        import io

        try:
            pdf_bytes = uploaded_file.getvalue()
            max_pdf_size = 25 * 1024 * 1024
            max_pdf_pages = 500

            if len(pdf_bytes) > max_pdf_size:
                raise ValueError("PDF exceeds the 25 MB upload limit.")

            pdf_reader = PdfReader(io.BytesIO(pdf_bytes), strict=False)

            if pdf_reader.is_encrypted:
                raise ValueError(
                    "This PDF is password-protected. Upload an unlocked copy."
                )

            page_count = len(pdf_reader.pages)
            if page_count == 0:
                raise ValueError("The uploaded PDF contains no pages.")
            if page_count > max_pdf_pages:
                raise ValueError(
                    f"PDF contains {page_count} pages; the limit is {max_pdf_pages}."
                )

            st.success("PDF uploaded successfully!")
            st.write(f"**Number of pages:** {page_count}")

            extracted_pages = []
            page_texts = []
            pages_with_errors = []

            for page_number, pdf_page in enumerate(pdf_reader.pages, start=1):
                try:
                    page_text = pdf_page.extract_text() or ""
                except Exception as page_error:
                    page_text = ""
                    pages_with_errors.append(
                        f"Page {page_number}: {page_error}"
                    )

                page_texts.append(page_text)
                extracted_pages.append(
                    f"\n\n--- Page {page_number} ---\n\n{page_text}"
                )

            extracted_text = "".join(extracted_pages)
            has_text = has_readable_text(page_texts)

            if pages_with_errors:
                st.warning(
                    "Some pages could not be extracted completely. "
                    "Review the original PDF before relying on the results."
                )
                st.caption("; ".join(pages_with_errors))

            if not has_text:
                st.warning(
                    "No readable text was extracted. This PDF may be scanned "
                    "or image-only; OCR is not currently enabled."
                )

            if has_text:

                # Extract project information
                st.subheader("Automatically Extracted Information")

                extracted_information = extract_project_information(
                    extracted_text
                )

                if extracted_information:
                    information_df = pd.DataFrame(
                        list(extracted_information.items()),
                        columns=["Field", "Extracted Value"]
                    )

                    st.dataframe(
                        information_df,
                        use_container_width=True,
                        hide_index=True
                    )
                else:
                    st.warning(
                        "No matching project information was found."
                    )

                # Extract vendor quotations
                st.subheader("Automatically Extracted Vendor Quotations")

                vendor_quotations = extract_vendor_quotations(
                    extracted_text
                )

                if vendor_quotations:
                    quotations_df = pd.DataFrame(
                        vendor_quotations
                    )

                    st.dataframe(
                        quotations_df,
                        use_container_width=True,
                        hide_index=True
                    )
                else:
                    st.info(
                        "No vendor quotations were found in this document."
                    )

                # Rule-based procurement risk analysis
                if vendor_quotations:
                    st.divider()
                    st.subheader("Procurement Risk Analysis")
                    st.caption(
                        "Rule-based review flags based on extracted text. "
                        "These are not verified findings and require human review."
                    )

                    risk_observations = analyze_procurement_risks(
                        vendor_quotations,
                        extracted_information
                    )

                    risk_summary = calculate_procurement_risk_score(risk_observations)
                    score_col, level_col, high_col, review_col = st.columns(4)
                    score_col.metric("Procurement Risk Score", f"{risk_summary['score']}/100")
                    level_col.metric("Overall Risk Level", risk_summary["level"])
                    high_col.metric("High-priority flags", risk_summary["high_count"])
                    review_col.metric("Review flags", risk_summary["review_count"])
                    st.progress(risk_summary["score"] / 100)
                    st.caption(
                        "Scoring method: High-priority flag = 30 points; "
                        "Review flag = 10 points; maximum = 100. "
                        "Low: 0–10, Medium: 20–40, High: 50–100."
                    )
                    st.write(risk_summary["explanation"])

                    if risk_observations:
                        st.dataframe(
                            pd.DataFrame(risk_observations),
                            use_container_width=True,
                            hide_index=True
                        )
                    else:
                        st.info(
                            "No rule-based review flags were generated "
                            "from the extracted fields. The score is not proof of zero risk."
                        )

                    st.info(
                        "Verify quotation scope, taxes, product specifications, "
                        "vendor credentials, delivery feasibility and "
                        "contractual terms before making a procurement decision."
                    )

                    st.subheader("Download Management Decision Report")
                    st.caption(
                        "Creates a PDF containing extracted project details, vendor quotations, "
                        "the risk score and findings requiring review."
                    )
                    try:
                        report_pdf = generate_procurement_decision_report_pdf(
                            extracted_information,
                            vendor_quotations,
                            risk_observations,
                            risk_summary
                        )
                        st.download_button(
                            "Download Procurement Decision Report (PDF)",
                            data=report_pdf,
                            file_name="urbanops_procurement_decision_report.pdf",
                            mime="application/pdf",
                            use_container_width=True
                        )
                    except ImportError:
                        st.warning(
                            "PDF report generation needs ReportLab. Install it in your "
                            "UrbanOps virtual environment with: pip install reportlab"
                        )
                    except Exception as report_error:
                        st.error(f"Could not generate the PDF report: {report_error}")

                # Review and import extracted quotations
                if vendor_quotations:

                    st.divider()
                    st.subheader("Review and Import Quotations")

                    vendors = load_vendors()
                    rfqs = load_rfqs()

                    if vendors.empty:
                        st.warning(
                            "Register vendors before importing quotations."
                        )

                    elif rfqs.empty:
                        st.warning(
                            "Create an RFQ before importing quotations."
                        )

                    else:
                        vendor_ids = vendors["vendor_id"].tolist()
                        vendor_names = vendors["vendor_name"].tolist()
                        selected_vendors = []

                        with st.form("import_extracted_quotations"):

                            rfq_options = rfqs["rfq_id"].tolist()

                            selected_rfq = st.selectbox(
                                "Select the RFQ for these quotations",
                                rfq_options,
                                format_func=lambda x: (
                                    f"RFQ {x} - "
                                    f"{rfqs.loc[rfqs['rfq_id'] == x, 'description'].iloc[0]}"
                                )
                            )

                            st.caption(
                                "Check every vendor match before confirming. "
                                "Unmatched names are left unselected."
                            )

                            for index, quotation in enumerate(
                                vendor_quotations
                            ):

                                exact_match = [
                                    i for i, name in enumerate(vendor_names)
                                    if name.strip().lower()
                                    == quotation["Vendor Name"].strip().lower()
                                ]

                                default_index = (
                                    exact_match[0] + 1 if exact_match else 0
                                )

                                st.write(
                                    f"**Extracted vendor: "
                                    f"{quotation['Vendor Name']}**"
                                )

                                vendor_options = [None] + vendor_ids

                                selected_vendor = st.selectbox(
                                    "Match to registered vendor",
                                    vendor_options,
                                    index=default_index,
                                    format_func=lambda x: (
                                        "— Select a registered vendor —"
                                        if x is None
                                        else vendors.loc[
                                            vendors["vendor_id"] == x,
                                            "vendor_name"
                                        ].iloc[0]
                                    ),
                                    key=f"import_vendor_{index}"
                                )

                                selected_vendors.append(selected_vendor)

                            confirm_import = st.form_submit_button(
                                "Confirm and Import Quotations",
                                use_container_width=True
                            )

                        if confirm_import:

                            if any(
                                vendor_id is None
                                for vendor_id in selected_vendors
                            ):
                                st.error(
                                    "Import not started. Please match every "
                                    "extracted vendor to a registered vendor."
                                )

                            else:
                                import_results = []

                                for quotation, vendor_id in zip(
                                    vendor_quotations,
                                    selected_vendors
                                ):

                                    try:
                                        saved = save_extracted_quotation(
                                            selected_rfq,
                                            vendor_id,
                                            quotation["Quotation Amount (INR)"],
                                            quotation["Delivery Period (Days)"],
                                            quotation["Payment Terms"]
                                        )

                                        if saved:
                                            status = "Imported successfully"
                                        else:
                                            status = (
                                                "Skipped — quotation already "
                                                "exists for this RFQ and vendor"
                                            )

                                    except Exception as error:
                                        status = f"Failed — {error}"

                                    import_results.append({
                                        "Vendor": quotation["Vendor Name"],
                                        "Quotation Amount (INR)": (
                                            quotation["Quotation Amount (INR)"]
                                        ),
                                        "Delivery (Days)": (
                                            quotation["Delivery Period (Days)"]
                                        ),
                                        "Import Result": status
                                    })

                                results_df = pd.DataFrame(import_results)
                                st.subheader("Quotation Import Results")
                                st.dataframe(
                                    results_df,
                                    use_container_width=True,
                                    hide_index=True
                                )

                                imported_count = sum(
                                    result["Import Result"]
                                    == "Imported successfully"
                                    for result in import_results
                                )
                                skipped_count = sum(
                                    result["Import Result"].startswith("Skipped")
                                    for result in import_results
                                )
                                failed_count = sum(
                                    result["Import Result"].startswith("Failed")
                                    for result in import_results
                                )

                                col1, col2, col3 = st.columns(3)
                                col1.metric("Imported", imported_count)
                                col2.metric("Skipped", skipped_count)
                                col3.metric("Failed", failed_count)

                                if failed_count:
                                    st.error(
                                        "One or more quotations could not be "
                                        "imported. Review the results above."
                                    )
                                elif skipped_count and not imported_count:
                                    st.info(
                                        "No new records were created. All "
                                        "selected quotations already existed."
                                    )
                                else:
                                    st.success(
                                        "Quotation import process completed."
                                    )


                # Display extracted text
                st.subheader("Extracted Document Text")

                st.text_area(
                    "Document contents",
                    value=extracted_text,
                    height=400
                )

                st.download_button(
                    "Download Extracted Text",
                    data=extracted_text,
                    file_name="extracted_document.txt",
                    mime="text/plain"
                )

            else:
                st.warning(
                    "No readable text was found. "
                    "This PDF may contain scanned images."
                )

        except Exception as error:
            st.error(f"Could not read this PDF: {error}")