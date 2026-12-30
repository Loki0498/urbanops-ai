"""Builds the downloadable PDF reports."""
import textwrap


def _wrap(text, width=110):
    """Wrap long lines, which would otherwise run off the page."""
    lines = [textwrap.fill(line, width) for line in text.replace("₹", "INR ").splitlines()]
    return "\n".join(lines)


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
        SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle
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


def generate_ai_procurement_report_pdf(rfq_id, question, source_context, answer, checks):
    """Create a PDF with the RFQ context, the Gemini analysis and its check results."""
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
        Paragraph(
            "<b>Automatic checks: passed.</b> Every claim the app could detect matches "
            "the records. Other statements are not checked."
            if checks["passed"] else
            "<b>AUTOMATIC CHECKS FAILED. Do not rely on this analysis until the points "
            "in section 4 have been reviewed.</b>",
            styles["AIBody"]
        ),
        Paragraph("1. Management Question", styles["AISection"]),
        Paragraph(escape(question).replace("₹", "INR ").replace("\n", "<br/>"), styles["AIBody"]),
        Paragraph("2. Source Data Retrieved from UrbanOps AI", styles["AISection"]),
        Preformatted(_wrap(source_context), styles["AIContext"]),
        Paragraph("3. Gemini AI Analysis", styles["AISection"]),
    ]

    # Preserve the AI response as readable text without interpreting
    # model-generated Markdown as ReportLab markup.
    for line in answer.splitlines():
        # The standard PDF fonts have no rupee sign.
        cleaned = line.strip().replace("₹", "INR ").replace("**", "")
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

    story.append(Paragraph("4. Automatic Check Results", styles["AISection"]))
    for name, passed in checks["summary"].items():
        story.append(Paragraph(
            f"{'Passed' if passed else 'NEEDS REVIEW'}: {escape(name)}", styles["AIBody"]
        ))
    for row in checks["facts"]:
        if not row["overall_match"]:
            story.append(Paragraph(
                f"Quotation {escape(str(row.get('quotation_id', 'data')))}: "
                f"{escape(row.get('status', 'values do not match the database'))}",
                styles["AIBody"]
            ))
    for row in checks["narrative"] + checks["numerical"]:
        if not row["passed"]:
            stated = row.get("statement", row.get("AI stated", ""))
            story.append(Paragraph(
                escape(f"{row['claim']}. AI stated: {stated}. Records show: {row['expected']}")
                .replace("₹", "INR "),
                styles["AIBody"]
            ))

    story.extend([
        Spacer(1, 10),
        Paragraph("5. Important Limitations", styles["AISection"]),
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
