"""Creates the sample documents and access rules for a fictional company, Meridian Software.

Run from the project folder:  python data/make_documents.py
"""
import json
import zipfile
from pathlib import Path
from xml.sax.saxutils import escape

from reportlab.lib import colors
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.platypus import Paragraph, SimpleDocTemplate, Table, TableStyle

OUT = Path(__file__).parent / "documents"

ALL = ["intern", "employee", "engineer", "hr_manager", "finance_manager", "legal_counsel", "executive"]
STAFF = ALL[1:]
ENG = ["engineer", "executive"]
HR = ["hr_manager", "executive"]
FIN = ["finance_manager", "executive"]
LEGAL = ["legal_counsel", "executive"]
EXEC = ["executive"]

# (doc_id, format, department, sensitivity, allowed_roles, title, sections)
# A section is (heading, text) or (heading, [table rows]).
DOCS = [
    # ---------------- HR ----------------
    ("hr_leave_policy", "md", "hr", "public", ALL, "Leave Policy", [
        ("Annual Leave", "Full-time employees receive 18 days of annual leave per calendar year. Up to 6 unused days carry forward to the next year."),
        ("Sick Leave", "Employees receive 10 days of sick leave per year. A medical certificate is required for absences longer than 2 consecutive days."),
        ("Interns", "Interns receive 1 day of leave for every completed month."),
    ]),
    ("hr_travel_policy", "docx", "hr", "internal", STAFF, "Travel and Expense Policy", [
        ("Meals", "Employees can claim up to $75 per day for meals while travelling on company business."),
        ("Lodging", [["City type", "Nightly limit"], ["Metro", "$180"], ["Other", "$120"]]),
        ("Submitting Claims", "Expense claims must be submitted within 30 days of the trip with receipts for any amount above $25."),
    ]),
    ("hr_remote_work", "md", "hr", "public", ALL, "Remote Work Policy", [
        ("Eligibility", "Employees who have completed 3 months may work remotely up to 5 days a week with manager approval."),
        ("Core Hours", "Remote staff must be available from 11:00 to 16:00 India time."),
        ("Equipment", "The company provides a laptop and a one-time home office allowance of $300."),
    ]),
    ("hr_onboarding", "pdf", "hr", "public", ALL, "Onboarding Guide", [
        ("First Day", "New joiners collect their laptop and set up multi-factor authentication on the first day."),
        ("Probation", "The probation period is 6 months. A review is held in the fifth month."),
        ("Buddy Programme", "Every new joiner is assigned a buddy for the first 60 days."),
    ]),
    ("hr_performance_review", "docx", "hr", "internal", STAFF, "Performance Review Process", [
        ("Cycle", "Reviews run twice a year, in April and October."),
        ("Ratings", [["Rating", "Meaning"], ["1", "Needs improvement"], ["3", "Meets expectations"], ["5", "Outstanding"]]),
        ("Appeals", "An employee may appeal a rating within 10 working days."),
    ]),
    ("hr_salary_bands", "pdf", "hr", "restricted", HR, "Salary Bands", [
        ("Engineering Bands", [["Level", "Annual range (INR lakh)"], ["L1", "6 to 10"], ["L2", "11 to 18"], ["L3", "19 to 30"]]),
        ("Increments", "The standard annual increment budget is 9 percent of total payroll."),
    ]),
    ("hr_disciplinary_log", "md", "hr", "restricted", HR, "Disciplinary Case Summary", [
        ("Open Cases", "Two disciplinary cases were open at the end of September, both related to attendance."),
        ("Procedure", "A written warning stays on record for 12 months."),
    ]),
    ("hr_benefits", "txt", "hr", "internal", STAFF, "Employee Benefits", [
        ("Health Insurance", "Health insurance covers each employee, spouse and two children up to INR 5 lakh per year."),
        ("Learning Budget", "Each employee has a learning budget of $400 per year."),
    ]),
    # ---------------- Finance ----------------
    ("fin_q3_revenue", "pdf", "finance", "restricted", FIN, "Q3 Revenue Report", [
        ("Summary", "Q3 revenue was $4.2 million, up 12 percent from Q2."),
        ("By Product", [["Product", "Revenue"], ["Ledger Cloud", "$2.6 million"], ["Payroll Suite", "$1.1 million"], ["Services", "$0.5 million"]]),
        ("Margin", "Gross margin for the quarter was 68 percent."),
    ]),
    ("fin_annual_budget", "docx", "finance", "restricted", FIN, "Annual Budget", [
        ("Allocation", [["Department", "Budget"], ["Engineering", "$5.5 million"], ["Sales", "$2.8 million"], ["HR", "$0.7 million"]]),
        ("Contingency", "A contingency reserve of $600,000 is held for unplanned costs."),
    ]),
    ("fin_procurement", "md", "finance", "internal", STAFF, "Procurement Policy", [
        ("Approval Limits", [["Amount", "Approver"], ["Up to $1,000", "Team lead"], ["$1,001 to $10,000", "Department head"], ["Above $10,000", "Chief Financial Officer"]]),
        ("Quotes", "Purchases above $5,000 require three vendor quotes."),
    ]),
    ("fin_invoice_processing", "txt", "finance", "internal", STAFF, "Invoice Processing", [
        ("Payment Terms", "Approved vendor invoices are paid 45 days after receipt."),
        ("Submission", "Vendors must quote a purchase order number on every invoice."),
    ]),
    ("fin_cash_position", "md", "finance", "restricted", FIN, "Cash Position Memo", [
        ("Cash", "Cash and short-term deposits stood at $7.9 million at the end of September."),
        ("Runway", "At the current spend rate the runway is 26 months."),
    ]),
    ("fin_audit_findings", "pdf", "finance", "confidential", FIN + ["legal_counsel"], "Internal Audit Findings", [
        ("Finding 1", "14 expense claims were approved without receipts in the second quarter."),
        ("Action", "Finance will block claims without receipts from November."),
    ]),
    ("fin_expense_cards", "docx", "finance", "internal", STAFF, "Corporate Card Rules", [
        ("Limits", "The default monthly limit on a corporate card is $2,000."),
        ("Lost Cards", "A lost card must be reported to Finance within 24 hours."),
    ]),
    ("fin_acquisition_plan", "md", "finance", "restricted", EXEC, "Acquisition Plan", [
        ("Target", "The board is evaluating the purchase of a small analytics company code-named Kestrel."),
        ("Price", "The proposed price is $3.1 million."),
    ]),
    # ---------------- Engineering ----------------
    ("eng_coding_standards", "md", "engineering", "internal", STAFF, "Coding Standards", [
        ("Reviews", "Every pull request needs one approval before it is merged."),
        ("Testing", "New code must have at least 80 percent line coverage."),
    ]),
    ("eng_incident_runbook", "md", "engineering", "internal", ENG, "Incident Runbook", [
        ("Severity", [["Level", "Response time"], ["SEV1", "15 minutes"], ["SEV2", "1 hour"], ["SEV3", "Next working day"]]),
        ("Postmortem", "A written postmortem is due within 5 working days of any SEV1 incident."),
    ]),
    ("eng_release_process", "docx", "engineering", "internal", STAFF, "Release Process", [
        ("Schedule", "Production releases happen every second Tuesday."),
        ("Freeze", "A code freeze runs from 20 December to 2 January."),
    ]),
    ("eng_architecture", "pdf", "engineering", "confidential", ENG, "Platform Architecture", [
        ("Services", "Ledger Cloud runs as 9 Java services behind an API gateway."),
        ("Data", "PostgreSQL is the primary database and Kafka carries events between services."),
    ]),
    ("eng_security_practices", "md", "engineering", "internal", STAFF, "Security Practices", [
        ("Passwords", "Passwords must be at least 14 characters and stored in the company password manager."),
        ("Reporting", "Suspected phishing emails must be forwarded to the security team immediately."),
    ]),
    ("eng_oncall", "txt", "engineering", "internal", ENG, "On-Call Rota", [
        ("Rotation", "Engineers rotate on call weekly, starting Monday at 10:00."),
        ("Allowance", "The on-call allowance is $150 per week."),
    ]),
    ("eng_backup_policy", "md", "engineering", "confidential", ENG, "Backup and Recovery", [
        ("Frequency", "Database backups run every 6 hours and are kept for 35 days."),
        ("Targets", "The recovery time objective is 4 hours and the recovery point objective is 6 hours."),
    ]),
    ("eng_dev_setup", "md", "engineering", "public", ALL, "Developer Setup", [
        ("Tools", "Developers use Java 21, Maven and Docker."),
        ("Access", "Repository access is requested through the IT helpdesk."),
    ]),
    # ---------------- Legal ----------------
    ("legal_code_of_conduct", "pdf", "legal", "public", ALL, "Code of Conduct", [
        ("Gifts", "Employees may not accept gifts worth more than $50 from a vendor."),
        ("Conflicts", "Any outside paid work must be declared to HR in writing."),
    ]),
    ("legal_data_retention", "docx", "legal", "internal", STAFF, "Data Retention Policy", [
        ("Periods", [["Record", "Kept for"], ["Financial records", "8 years"], ["Job applications", "2 years"], ["System logs", "180 days"]]),
        ("Deletion", "Expired records are deleted in the first week of each quarter."),
    ]),
    ("legal_nda_template", "md", "legal", "internal", STAFF, "Non-Disclosure Agreement Guide", [
        ("Duration", "The standard non-disclosure agreement lasts 3 years."),
        ("Signature", "Only a director may sign on behalf of the company."),
    ]),
    ("legal_litigation_status", "pdf", "legal", "restricted", LEGAL, "Litigation Status", [
        ("Open Matter", "A former vendor has filed a claim of $240,000 over contract termination."),
        ("Outlook", "External counsel expects a settlement near $90,000."),
    ]),
    ("legal_client_contracts", "docx", "legal", "confidential", LEGAL + ["finance_manager"], "Key Client Contracts", [
        ("Renewals", "The largest client contract is worth $900,000 a year and renews in March."),
        ("Liability", "Liability is capped at 12 months of fees."),
    ]),
    ("legal_privacy_notice", "md", "legal", "public", ALL, "Privacy Notice", [
        ("Requests", "Requests to access personal data are answered within 30 days."),
        ("Contact", "Privacy questions go to the data protection officer."),
    ]),
    ("legal_open_source", "txt", "legal", "internal", STAFF, "Open Source Usage", [
        ("Allowed Licences", "MIT, Apache 2.0 and BSD libraries may be used without approval."),
        ("Restricted Licences", "GPL and AGPL libraries need written approval from Legal."),
    ]),
    # Deliberately has no access rule: it must default to the most restrictive setting.
    ("legal_unclassified_note", "md", "legal", None, None, "Board Meeting Note", [
        ("Note", "The board discussed changing the company's registered office next year."),
    ]),
]


def as_markdown(title, sections):
    lines = [f"# {title}", ""]
    for heading, body in sections:
        lines += [f"## {heading}", ""]
        if isinstance(body, str):
            lines.append(body)
        else:
            lines.append("| " + " | ".join(body[0]) + " |")
            lines.append("|" + "---|" * len(body[0]))
            lines += ["| " + " | ".join(row) + " |" for row in body[1:]]
        lines.append("")
    return "\n".join(lines)


def write_docx(path, title, sections):
    def para(text, style=None):
        props = f'<w:pPr><w:pStyle w:val="{style}"/></w:pPr>' if style else ""
        return f"<w:p>{props}<w:r><w:t xml:space=\"preserve\">{escape(text)}</w:t></w:r></w:p>"

    def table(rows):
        cells = "".join(
            "<w:tr>" + "".join(f"<w:tc><w:tcPr/>{para(c)}</w:tc>" for c in row) + "</w:tr>" for row in rows
        )
        grid = "<w:gridCol/>" * len(rows[0])
        return f"<w:tbl><w:tblPr/><w:tblGrid>{grid}</w:tblGrid>{cells}</w:tbl>"

    body = para(title, "Heading1")
    for heading, content in sections:
        body += para(heading, "Heading2")
        body += para(content) if isinstance(content, str) else table(content)

    ns = 'xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"'
    styles = "".join(
        f'<w:style w:type="paragraph" w:styleId="Heading{n}"><w:name w:val="heading {n}"/></w:style>' for n in (1, 2)
    )
    rel = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
    pkg = "http://schemas.openxmlformats.org/package/2006"
    word = "application/vnd.openxmlformats-officedocument.wordprocessingml"
    files = {
        "[Content_Types].xml": f'<Types xmlns="{pkg}/content-types">'
        f'<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
        f'<Override PartName="/word/document.xml" ContentType="{word}.document.main+xml"/>'
        f'<Override PartName="/word/styles.xml" ContentType="{word}.styles+xml"/></Types>',
        "_rels/.rels": f'<Relationships xmlns="{pkg}/relationships">'
        f'<Relationship Id="rId1" Type="{rel}/officeDocument" Target="word/document.xml"/></Relationships>',
        "word/_rels/document.xml.rels": f'<Relationships xmlns="{pkg}/relationships">'
        f'<Relationship Id="rId1" Type="{rel}/styles" Target="styles.xml"/></Relationships>',
        "word/document.xml": f"<w:document {ns}><w:body>{body}</w:body></w:document>",
        "word/styles.xml": f'<w:styles {ns}><w:style w:type="paragraph" w:default="1" w:styleId="Normal"><w:name w:val="Normal"/></w:style>{styles}</w:styles>',
    }
    with zipfile.ZipFile(path, "w") as z:
        for name, xml in files.items():
            z.writestr(name, xml)


def write_pdf(path, title, sections):
    styles = getSampleStyleSheet()
    story = [Paragraph(title, styles["Heading1"])]
    for heading, body in sections:
        story.append(Paragraph(heading, styles["Heading2"]))
        if isinstance(body, str):
            story.append(Paragraph(body, styles["BodyText"]))
        else:
            story.append(Table(body, style=TableStyle([("GRID", (0, 0), (-1, -1), 0.5, colors.grey)])))
    SimpleDocTemplate(str(path)).build(story)


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    rules = {}
    for doc_id, fmt, department, sensitivity, roles, title, sections in DOCS:
        path = OUT / f"{doc_id}.{fmt}"
        if fmt == "docx":
            write_docx(path, title, sections)
        elif fmt == "pdf":
            write_pdf(path, title, sections)
        else:
            path.write_text(as_markdown(title, sections), encoding="utf-8")
        if roles is not None:
            rules[doc_id] = {"department": department, "sensitivity": sensitivity, "allowed_roles": roles}
    (OUT.parent / "access_rules.json").write_text(json.dumps(rules, indent=2), encoding="utf-8")
    print(f"{len(DOCS)} documents written, {len(rules)} with access rules")


if __name__ == "__main__":
    main()
