"""Generate the synthetic document eval set (40 documents) with known answers.

Usage: python evals/gen/generate.py [out_dir]   (default: evals/data)
Writes the documents plus answers.json: [{doc, id, tag, question, answer}].
Tags: text | table | image | structure | notes. "image" answers exist only inside a picture.
The first 5 documents (the smoke eval set) are kept exactly as they were; questions and ids must
stay stable so earlier eval results remain comparable.
"""

import io
import json
import re
import sys
import xml.etree.ElementTree as ET
import zipfile
from pathlib import Path

from docx import Document
from openpyxl import Workbook
from PIL import Image, ImageDraw, ImageFont
from pptx import Presentation
from pptx.util import Inches


def _font(size):
    try:
        return ImageFont.truetype("arial.ttf", size)
    except OSError:
        return ImageFont.load_default(size)


def _bar_chart(title, bars):
    img = Image.new("RGB", (800, 500), "white")
    d = ImageDraw.Draw(img)
    d.text((20, 15), title, fill="black", font=_font(28))
    top = max(v for _, v in bars)
    w = 700 // len(bars)
    for i, (label, value) in enumerate(bars):
        x0 = 50 + i * w
        h = int(330 * value / top)
        d.rectangle([x0, 450 - h, x0 + w - 40, 450], fill=(60, 110, 200))
        d.text((x0, 455), label, fill="black", font=_font(22))
        d.text((x0, 450 - h - 32), f"{value}M", fill="black", font=_font(24))
    return _png(img)


def _org_chart(rows):
    img = Image.new("RGB", (800, 120 + 70 * len(rows)), "white")
    d = ImageDraw.Draw(img)
    d.text((20, 15), "Team leads", fill="black", font=_font(30))
    for i, (team, lead) in enumerate(rows):
        y = 80 + i * 70
        d.rectangle([20, y, 780, y + 55], outline="black", width=2)
        d.text((35, y + 12), f"{team}: {lead}", fill="black", font=_font(26))
    return _png(img)


def _png(img):
    buf = io.BytesIO()
    img.save(buf, "PNG")
    buf.seek(0)
    return buf


def spec_docx(path):
    doc = Document()
    doc.add_heading("Payments Service Spec v2", 0)
    doc.add_heading("Limits", 1)
    doc.add_paragraph("The maximum upload size for receipts is 25 MB. Requests time out after 40 seconds.")
    doc.add_heading("Ownership", 1)
    t = doc.add_table(rows=1, cols=3)
    for c, h in zip(t.rows[0].cells, ["Component", "Owner", "Deadline"]):
        c.text = h
    for row in [("Billing", "Ayse Demir", "2026-03-14"), ("Refunds", "Kerem Yilmaz", "2026-04-02"),
                ("Ledger", "Selin Kaya", "2026-05-19")]:
        for c, v in zip(t.add_row().cells, row):
            c.text = v
    doc.add_heading("Revenue", 1)
    doc.add_paragraph("Quarterly revenue is shown below.")
    doc.add_picture(_bar_chart("Revenue 2025", [("Q1", 3.1), ("Q2", 3.8), ("Q3", 4.7), ("Q4", 5.2)]), width=Inches(5))
    doc.save(path)
    return [
        ("text", "What is the maximum upload size for receipts?", "25 MB"),
        ("table", "Who owns the Refunds component?", "Kerem Yilmaz"),
        ("table", "What is the deadline for the Ledger component?", "2026-05-19"),
        ("image", "According to the revenue chart, what was Q3 revenue (in millions)?", "4.7"),
    ]


def requirements_docx(path):
    doc = Document()
    doc.add_heading("Mobile App Requirements", 0)
    sections = {
        "Security": ["Biometric login", "Session expiry after 15 minutes", "Certificate pinning"],
        "Offline": ["Cache last 50 orders", "Queue writes until online"],
        "Accessibility": ["Dynamic type", "Screen reader labels", "Minimum contrast 4.5:1", "Reduced motion"],
    }
    for name, items in sections.items():
        doc.add_heading(name, 1)
        for item in items:
            doc.add_paragraph(item, style="List Bullet")
    doc.save(path)
    return [
        ("structure", "How many requirements are listed under Accessibility? Answer with a number.", "4"),
        ("text", "After how many minutes does a session expire?", "15"),
        ("structure", "Which section contains 'Queue writes until online'?", "Offline"),
    ]


def sales_xlsx(path):
    wb = Workbook()
    data = {
        "2025": [("North", 120, 135, 150, 160), ("West", 90, 95, 101, 110), ("South", 70, 72, 80, 85)],
        "2026": [("North", 165, 170, 182, 190), ("West", 115, 121, 133, 140), ("South", 88, 90, 97, 99)],
    }
    wb.remove(wb.active)
    for sheet, rows in data.items():
        ws = wb.create_sheet(sheet)
        ws.append(["Region", "Q1", "Q2", "Q3", "Q4"])
        for r in rows:
            ws.append(r)
    wb.save(path)
    return [
        ("table", "In the 2025 sheet, what were West region Q3 sales?", "101"),
        ("table", "In the 2026 sheet, what were South region Q4 sales?", "99"),
        ("structure", "Which region had the highest Q1 sales in 2026?", "North"),
    ]


def inventory_xlsx(path):
    wb = Workbook()
    ws = wb.active
    ws.title = "Stock"
    ws.append(["SKU", "Name", "Warehouse", "Qty", "Unit price"])
    for i in range(1, 41):
        ws.append([f"SKU-{1000 + i}", f"Part {i}", ["IST", "ANK", "IZM"][i % 3], (i * 37) % 500, round(i * 1.75, 2)])
    wb.save(path)
    return [
        ("table", "What is the quantity of SKU-1023?", str((23 * 37) % 500)),
        ("table", "Which warehouse stores SKU-1031?", ["IST", "ANK", "IZM"][31 % 3]),
    ]


def deck_pptx(path):
    prs = Presentation()
    s = prs.slides.add_slide(prs.slide_layouts[0])
    s.shapes.title.text = "Project Atlas Kickoff"
    s.placeholders[1].text = "Q1 2026 planning"
    s = prs.slides.add_slide(prs.slide_layouts[1])
    s.shapes.title.text = "Timeline"
    s.placeholders[1].text = "Beta in March\nGA after security review"
    s.notes_slide.notes_text_frame.text = "Say out loud: the GA launch date is 2026-06-09."
    s = prs.slides.add_slide(prs.slide_layouts[5])
    s.shapes.title.text = "Teams"
    pic = s.shapes.add_picture(_org_chart([("Platform", "Deniz Arslan"), ("Mobile", "Ece Sahin"),
                                           ("Data", "Mert Aydin")]), Inches(1), Inches(1.6), width=Inches(8))
    pic._element.nvPicPr.cNvPr.set("descr", "Org chart")
    prs.save(path)
    return [
        ("text", "What is the title of the first slide?", "Project Atlas Kickoff"),
        ("notes", "According to the speaker notes, what is the GA launch date?", "2026-06-09"),
        ("image", "Who leads the Platform team?", "Deniz Arslan"),
    ]


# --- image renderers (PIL) ---------------------------------------------------

_COLORS = [(70, 114, 196), (237, 125, 49), (165, 165, 165), (112, 173, 71), (255, 192, 0), (143, 94, 176)]


def _line_chart(title, points):
    img = Image.new("RGB", (800, 500), "white")
    d = ImageDraw.Draw(img)
    d.text((20, 15), title, fill="black", font=_font(28))
    top = max(v for _, v in points)
    step = 640 // (len(points) - 1)
    coords = [(80 + i * step, 450 - int(330 * v / top)) for i, (_, v) in enumerate(points)]
    d.line(coords, fill=(60, 110, 200), width=3)
    for (x, y), (label, value) in zip(coords, points):
        d.ellipse([x - 5, y - 5, x + 5, y + 5], fill=(60, 110, 200))
        d.text((x - 14, y - 34), str(value), fill="black", font=_font(22))
        d.text((x - 14, 458), label, fill="black", font=_font(20))
    return _png(img)


def _pie_chart(title, slices):
    img = Image.new("RGB", (800, 520), "white")
    d = ImageDraw.Draw(img)
    d.text((20, 15), title, fill="black", font=_font(28))
    total = sum(v for _, v in slices)
    start = -90
    for i, (label, value) in enumerate(slices):
        span = 360 * value / total
        d.pieslice([60, 60, 460, 460], start, start + span, fill=_COLORS[i % len(_COLORS)],
                   outline="white", width=3)
        d.rectangle([500, 70 + i * 45, 524, 94 + i * 45], fill=_COLORS[i % len(_COLORS)])
        d.text((535, 70 + i * 45), f"{label} {round(100 * value / total)}%", fill="black", font=_font(24))
        start += span
    return _png(img)


def _pic_table(headers, rows):
    """A table that exists only as a picture (no equivalent text/table in the doc)."""
    cols = len(headers)
    cw = 760 // cols
    img = Image.new("RGB", (800, 90 + 50 * (len(rows) + 1)), "white")
    d = ImageDraw.Draw(img)
    for r, cells in enumerate([headers] + rows):
        y = 40 + r * 50
        if r == 0:
            d.rectangle([20, y, 780, y + 50], fill=(205, 220, 240))
        for c, text in enumerate(cells):
            d.rectangle([20 + c * cw, y, 20 + (c + 1) * cw, y + 50], outline="black", width=2)
            d.text((34 + c * cw, y + 13), str(text), fill="black", font=_font(22))
    return _png(img)


def _diagram(boxes, horizontal=False):
    """Labelled flow diagram: boxes with a caption line and a value line, arrows between."""
    if horizontal:
        img = Image.new("RGB", (800, 200), "white")
        d = ImageDraw.Draw(img)
        bw, gap = 160, 40
        for i, (label, value) in enumerate(boxes):
            x = 20 + i * (bw + gap)
            d.rectangle([x, 50, x + bw, 140], outline="black", width=2)
            d.text((x + 14, 62), label, fill="black", font=_font(22))
            d.text((x + 14, 96), value, fill="black", font=_font(26))
            if i:
                d.line([x - gap, 95, x - 8, 95], fill="black", width=3)
                d.polygon([x - 8, 95, x - 18, 88, x - 18, 102], fill="black")
    else:
        img = Image.new("RGB", (800, 70 + 130 * len(boxes)), "white")
        d = ImageDraw.Draw(img)
        for i, (label, value) in enumerate(boxes):
            y = 30 + i * 130
            d.rectangle([250, y, 550, y + 80], outline="black", width=2)
            d.text((270, y + 12), label, fill="black", font=_font(22))
            d.text((270, y + 44), value, fill="black", font=_font(26))
            if i < len(boxes) - 1:
                d.line([400, y + 80, 400, y + 124], fill="black", width=3)
                d.polygon([400, y + 130, 393, y + 118, 407, y + 118], fill="black")
    return _png(img)


# --- cached formula values ---------------------------------------------------

def _cache_formula_values(path, cached):
    """openpyxl writes formulas without cached results, but markitdown reads xlsx through
    pandas (data_only) and would show empty cells - inject the computed <v> into the XML."""
    NS = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"
    RNS = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}"
    with zipfile.ZipFile(path) as z:
        parts = {n: z.read(n) for n in z.namelist()}
    rels = {r.get("Id"): r.get("Target") for r in ET.fromstring(parts["xl/_rels/workbook.xml.rels"])}
    files = {}
    for sh in ET.fromstring(parts["xl/workbook.xml"]).iter(f"{NS}sheet"):
        t = rels[sh.get(f"{RNS}id")].lstrip("/")
        files[sh.get("name")] = t if t.startswith("xl/") else "xl/" + t
    for sheet, refs in cached.items():
        xml = parts[files[sheet]].decode("utf-8")
        for ref, value in refs.items():
            xml, n = re.subn(rf'(<c r="{ref}"[^>]*>)<f>([^<]*)</f>(?:<v></v>)?</c>',
                             rf"\1<f>\2</f><v>{value}</v></c>", xml)
            if n != 1:
                raise ValueError(f"{path}: cached value for {sheet}!{ref}: {n} formula cells matched")
        parts[files[sheet]] = xml.encode("utf-8")
    tmp = Path(str(path) + ".tmp")
    with zipfile.ZipFile(tmp, "w", zipfile.ZIP_DEFLATED) as z:
        for n, b in parts.items():
            z.writestr(n, b)
    tmp.replace(path)


# --- doc helpers ---------------------------------------------------------------

def _docx_table(doc, headers, rows):
    t = doc.add_table(rows=1, cols=len(headers))
    for c, h in zip(t.rows[0].cells, headers):
        c.text = h
    for row in rows:
        for c, v in zip(t.add_row().cells, row):
            c.text = v
    return t


def _slide_title(prs, title, subtitle):
    s = prs.slides.add_slide(prs.slide_layouts[0])
    s.shapes.title.text = title
    s.placeholders[1].text = subtitle
    return s


def _slide_bullets(prs, title, lines):
    s = prs.slides.add_slide(prs.slide_layouts[1])
    s.shapes.title.text = title
    s.placeholders[1].text = "\n".join(lines)
    return s


def _slide_pic(prs, title, png, descr):
    s = prs.slides.add_slide(prs.slide_layouts[5])
    s.shapes.title.text = title
    pic = s.shapes.add_picture(png, Inches(1), Inches(1.6), width=Inches(8))
    pic._element.nvPicPr.cNvPr.set("descr", descr)
    return s


def _slide_table(prs, title, headers, rows):
    s = prs.slides.add_slide(prs.slide_layouts[5])
    s.shapes.title.text = title
    shape = s.shapes.add_table(len(rows) + 1, len(headers), Inches(1), Inches(1.8),
                               Inches(8), Inches(0.8 * (len(rows) + 1)))
    tbl = shape.table
    for c, h in enumerate(headers):
        tbl.cell(0, c).text = h
    for r, row in enumerate(rows, 1):
        for c, v in enumerate(row):
            tbl.cell(r, c).text = v
    return s


def _notes(slide, text):
    slide.notes_slide.notes_text_frame.text = text


# --- new docx documents --------------------------------------------------------

def onboarding_docx(path):
    doc = Document()
    doc.add_heading("IT Onboarding Guide", 0)
    doc.add_heading("Accounts", 1)
    doc.add_paragraph("Your initial password must be at least 16 characters and is valid for 90 days.")
    doc.add_heading("Network", 1)
    doc.add_paragraph("Connect to the VPN with the GlobalProtect client; sessions expire after 12 hours.")
    doc.add_heading("Facilities", 1)
    doc.add_paragraph("Badge access to floors 3-5 is requested through the portal.")
    doc.save(path)
    return [
        ("text", "What is the minimum password length for new accounts?", "16"),
        ("text", "After how many hours does a VPN session expire?", "12"),
        ("structure", "Which section covers badge access?", "Facilities"),
    ]


def policy_docx(path):
    doc = Document()
    doc.add_heading("Travel and Expense Policy", 0)
    doc.add_paragraph("Meals during travel are reimbursed at fixed per-diem rates.")
    _docx_table(doc, ["City", "Per diem (EUR)"],
                [("Istanbul", "220"), ("Berlin", "260"), ("London", "310"), ("New York", "340")])
    doc.add_paragraph("Receipts above 500 EUR require manager approval before booking.")
    doc.save(path)
    return [
        ("text", "What is the per-diem rate for Berlin (EUR)?", "260"),
        ("table", "Which city has the highest per-diem rate?", "New York"),
        ("text", "Above what expense amount is manager approval required?", "500 EUR"),
    ]


def api_docx(path):
    doc = Document()
    doc.add_heading("Public API Reference", 0)
    doc.add_heading("Authentication", 1)
    doc.add_paragraph("Send the API key in the X-Api-Key header. Keys rotate every 180 days.")
    doc.add_heading("Rate limits", 1)
    _docx_table(doc, ["Endpoint", "Limit"],
                [("/search", "60 req/min"), ("/export", "10 req/min"), ("/webhooks", "120 req/min")])
    doc.add_heading("Errors", 1)
    doc.add_paragraph("Rate-limit breaches return HTTP 429 with a Retry-After header.")
    doc.save(path)
    return [
        ("table", "What is the rate limit for the /export endpoint?", "10"),
        ("text", "How often do API keys rotate?", "180 days"),
        ("structure", "Which section lists the rate limit for /search?", "Rate limits"),
    ]


def budget_docx(path):
    doc = Document()
    doc.add_heading("2026 Department Budget", 0)
    doc.add_paragraph("Office budgets in thousand EUR. Regions group their local offices.")
    t = _docx_table(doc, ["Region", "Office", "Budget"],
                    [("EMEA", "Berlin", "480"), ("", "Madrid", "210"),
                     ("APAC", "Singapore", "350"), ("", "Tokyo", "290")])
    t.cell(1, 0).merge(t.cell(2, 0))  # merged cells: one region spanning its offices
    t.cell(3, 0).merge(t.cell(4, 0))
    doc.save(path)
    return [
        ("table", "What is the budget for the Madrid office?", "210"),
        ("table", "What is the budget for the Tokyo office?", "290"),
        ("structure", "Which region covers Berlin and Madrid?", "EMEA"),
    ]


def roadmap_docx(path):
    doc = Document()
    doc.add_heading("Product Roadmap 2026", 0)
    doc.add_heading("Themes", 1)
    doc.add_paragraph("Feature delivery per month is shown below.")
    doc.add_picture(_bar_chart("Feature delivery 2026",
                               [("Jan", 12), ("Feb", 15), ("Mar", 14), ("Apr", 18), ("May", 21), ("Jun", 19)]),
                    width=Inches(5))
    doc.add_heading("Notes", 1)
    doc.add_paragraph("Dates may shift by up to two weeks. Scope is fixed for Q1.")
    doc.save(path)
    return [
        ("image", "According to the delivery chart, how many features were shipped in May?", "21"),
        ("text", "By how much may roadmap dates shift?", "two weeks"),
        ("structure", "Which section states that scope is fixed for Q1?", "Notes"),
    ]


def hr_docx(path):
    doc = Document()
    doc.add_heading("Employee Handbook Extract", 0)
    doc.add_heading("Leave", 1)
    doc.add_paragraph("Full-time employees receive 24 days of annual leave plus public holidays.")
    doc.add_heading("Compensation review", 1)
    _docx_table(doc, ["Level", "Bonus target"],
                [("L1", "5%"), ("L2", "8%"), ("L3", "12%"), ("L4", "18%")])
    doc.save(path)
    return [
        ("table", "What is the bonus target for level L3?", "12%"),
        ("text", "How many days of annual leave do full-time employees receive?", "24"),
        ("structure", "Which section contains the bonus target table?", "Compensation review"),
    ]


def incident_docx(path):
    doc = Document()
    doc.add_heading("Incident Postmortem INC-241", 0)
    doc.add_heading("Summary", 1)
    doc.add_paragraph("Checkout was unavailable for 47 minutes after a failed cache migration.")
    doc.add_heading("Timeline", 1)
    _docx_table(doc, ["Time (UTC)", "Event"],
                [("09:12", "deploy started"), ("09:18", "errors spike"),
                 ("09:31", "rollback decision"), ("09:59", "service restored")])
    doc.add_heading("Actions", 1)
    doc.add_paragraph("Add a staging check for cache migrations; owner: Fatima Noor, due 2026-02-20.")
    doc.save(path)
    return [
        ("table", "At what time (UTC) did errors spike?", "09:18"),
        ("text", "Who owns the staging-check action item?", "Fatima Noor"),
        ("structure", "Which section lists the rollback decision?", "Timeline"),
    ]


def sla_docx(path):
    doc = Document()
    doc.add_heading("Managed Hosting SLA", 0)
    _docx_table(doc, ["Service tier", "Uptime target", "Support response"],
                [("Standard", "99.5%", "8 hours"), ("Pro", "99.9%", "2 hours"),
                 ("Enterprise", "99.99%", "30 minutes")])
    doc.add_paragraph("Uptime is measured monthly; credits are issued automatically at 1.5x the outage ratio.")
    doc.save(path)
    return [
        ("table", "What is the uptime target for the Pro tier?", "99.9%"),
        ("table", "What is the support response time for the Enterprise tier?", "30 minutes"),
        ("text", "How are SLA credits calculated?", "1.5x"),
    ]


def vendor_docx(path):
    doc = Document()
    doc.add_heading("Vendor Selection: Cloud Storage", 0)
    doc.add_paragraph("The evaluation committee scored vendors on weighted criteria.")
    doc.add_picture(_pie_chart("Evaluation weights",
                               [("Storage cost", 45), ("Throughput", 25), ("Compliance", 18), ("Support", 12)]),
                    width=Inches(5))
    doc.add_paragraph("Finalists: Nordic Storage AB and Halcyon Cloud. Decision due 2026-03-30.")
    doc.save(path)
    return [
        ("image", "According to the evaluation weights chart, what percentage is assigned to Compliance?", "18"),
        ("text", "When is the final vendor decision due?", "2026-03-30"),
        ("text", "Which finalist company is not Nordic Storage AB?", "Halcyon Cloud"),
    ]


def training_docx(path):
    doc = Document()
    doc.add_heading("Support Team Training Plan", 0)
    doc.add_heading("Module 1: Tickets", 1)
    doc.add_paragraph("Triage rules", style="List Bullet")
    doc.add_paragraph("Severity 1 pages the on-call engineer", style="List Bullet 2")
    doc.add_paragraph("Severity 2 respond within 4 hours", style="List Bullet 2")
    doc.add_paragraph("Macros and templates", style="List Bullet")
    doc.add_heading("Module 2: Escalation", 1)
    doc.add_paragraph("When to escalate", style="List Bullet")
    doc.add_paragraph("Customer requests a manager", style="List Bullet 2")
    doc.add_paragraph("Legal terms are questioned", style="List Bullet 2")
    doc.add_paragraph("Escalation contacts", style="List Bullet")
    doc.save(path)
    return [
        ("structure", "Which module covers 'Macros and templates'?", "Tickets"),
        ("text", "Within how many hours must Severity 2 tickets be answered?", "4"),
        ("structure", "How many escalation triggers are listed under 'When to escalate'? Answer with a number.", "2"),
    ]


def design_docx(path):
    doc = Document()
    doc.add_heading("Search Latency Review", 0)
    doc.add_heading("Measurements", 1)
    doc.add_paragraph("p95 latency (ms) measured weekly after the index rebuild.")
    doc.add_picture(_line_chart("p95 latency by week",
                                [("W1", 180), ("W2", 165), ("W3", 140), ("W4", 120), ("W5", 112), ("W6", 104)]),
                    width=Inches(5))
    doc.add_heading("Goals", 1)
    doc.add_paragraph("Keep p95 under 100 ms by the end of the quarter.")
    doc.save(path)
    return [
        ("image", "According to the latency chart, what was the p95 latency in week 4?", "120"),
        ("text", "What is the p95 latency target for the end of the quarter?", "100 ms"),
        ("structure", "Which section states the 100 ms target?", "Goals"),
    ]


def charter_docx(path):
    doc = Document()
    doc.add_heading("Data Platform Guild Charter", 0)
    doc.add_heading("Members", 1)
    _docx_table(doc, ["Name", "Role"],
                [("Priya Raman", "Chair"), ("Jonas Weber", "Scribe"), ("Ayla Cicek", "Member")])
    doc.add_heading("Cadence", 1)
    doc.add_paragraph("The guild meets biweekly on Thursdays for 45 minutes.")
    doc.save(path)
    return [
        ("table", "Who chairs the Data Platform Guild?", "Priya Raman"),
        ("text", "How long are the guild meetings?", "45 minutes"),
        ("structure", "Which section lists guild roles?", "Members"),
    ]


def runbook_docx(path):
    doc = Document()
    doc.add_heading("On-call Runbook: Payments", 0)
    doc.add_paragraph("Escalation matrix shown below; follow it top to bottom.")
    doc.add_picture(_pic_table(["Stage", "Contact", "Channel"],
                               [("1", "Primary on-call", "PagerDuty"),
                                ("2", "Secondary on-call", "Slack #payments-oncall"),
                                ("3", "Engineering manager", "Phone")]),
                    width=Inches(6))
    doc.add_paragraph("Page the secondary only if the primary does not ack within 10 minutes.")
    doc.add_heading("Key services", 1)
    _docx_table(doc, ["Service", "Dashboard"],
                [("Checkout", "grafana/checkout"), ("Ledger", "grafana/ledger")])
    doc.save(path)
    return [
        ("image", "In the escalation matrix, which channel is used for stage 2?", "Slack #payments-oncall"),
        ("text", "After how many minutes without an ack should you page the secondary?", "10"),
        ("table", "Which dashboard monitors the Ledger service?", "grafana/ledger"),
    ]


def survey_docx(path):
    doc = Document()
    doc.add_heading("Order Processing Pipeline", 0)
    doc.add_paragraph("Each stage runs in its own worker pool; per-stage capacity is shown below.")
    doc.add_picture(_diagram([("Receive", "200/s"), ("Validate", "150/s"),
                              ("Charge", "90/s"), ("Ship", "120/s")], horizontal=True),
                    width=Inches(6))
    doc.add_paragraph("The pipeline is sized by its slowest stage.")
    doc.add_heading("Stage owners", 1)
    _docx_table(doc, ["Stage", "Owner"],
                [("Receive", "Tunc Bilir"), ("Validate", "Mira Holt"),
                 ("Charge", "Onur Keskin"), ("Ship", "Lena Vogt")])
    doc.save(path)
    return [
        ("image", "According to the pipeline diagram, what is the capacity of the Charge stage?", "90"),
        ("table", "Who owns the Ship stage?", "Lena Vogt"),
        ("structure", "Which section contains the names Mira Holt and Lena Vogt?", "Stage owners"),
    ]


# --- new xlsx documents --------------------------------------------------------

def expenses_xlsx(path):
    wb = Workbook()
    wb.remove(wb.active)
    travel = wb.create_sheet("Travel")
    travel.append(["Employee", "Amount"])
    for r in [("Deniz Kara", 410), ("Lucy Chen", 355), ("Omar Haddad", 480)]:
        travel.append(r)
    meals = wb.create_sheet("Meals")
    meals.append(["Employee", "Amount"])
    for r in [("Deniz Kara", 96), ("Lucy Chen", 74), ("Omar Haddad", 118)]:
        meals.append(r)
    total = wb.create_sheet("Total")
    total.append(["Category", "Amount"])
    total.append(["Travel", 1245])
    total.append(["Meals", 288])
    wb.save(path)
    return [
        ("table", "In the Travel sheet, what was Omar Haddad's expense?", "480"),
        ("table", "What is the total for the Meals category on the Total sheet?", "288"),
        ("structure", "On which sheet does the amount 74 appear?", "Meals"),
    ]


def payroll_xlsx(path):
    wb = Workbook()
    ws = wb.active
    ws.title = "Payroll"
    ws.append(["Employee", "Gross", "Tax", "Net"])
    for r in [("E-101", 5400), ("E-102", 6250), ("E-103", 7100)]:
        ws.append(r)
    for i, tax in zip(range(2, 5), [810, 940, 1065]):
        ws.cell(row=i, column=3, value=tax)
        ws.cell(row=i, column=4, value=f"=B{i}-C{i}")
    ws.append(["Total", "=SUM(B2:B4)", "=SUM(C2:C4)", "=SUM(D2:D4)"])
    wb.save(path)
    # formulas have no cached result until Excel opens the file; markitdown needs the <v>
    _cache_formula_values(path, {"Payroll": {"D2": 4590, "D3": 5310, "D4": 6035,
                                             "B5": 18750, "C5": 2815, "D5": 15935}})
    return [
        ("table", "What is the net pay for employee E-103?", "6035"),
        ("table", "What is the total gross pay in the Total row?", "18750"),
        ("text", "How many employees are in the payroll? Answer with a number.", "3"),
    ]


def forecast_xlsx(path):
    wb = Workbook()
    wb.remove(wb.active)
    base = wb.create_sheet("Base")
    base.append(["Month", "ARR"])
    for r in [("January", 120), ("February", 128), ("March", 141)]:
        base.append(r)
    stretch = wb.create_sheet("Stretch")
    stretch.append(["Month", "ARR"])
    for r in [("January", 132), ("February", 145), ("March", 163)]:
        stretch.append(r)
    wb.save(path)
    return [
        ("table", "On the Stretch sheet, what is the ARR forecast for February?", "145"),
        ("table", "On the Base sheet, what is the ARR forecast for March?", "141"),
        ("structure", "Which sheet has the higher March forecast?", "Stretch"),
    ]


def pricing_xlsx(path):
    wb = Workbook()
    wb.remove(wb.active)
    prices = wb.create_sheet("Prices")
    prices.append(["SKU", "Product", "Unit price"])
    for r in [("CUP-01", "Ceramic mug", "6.50"), ("BOT-02", "Steel bottle", "18.90"),
              ("TEE-03", "Cotton tee", "14.20")]:
        prices.append(r)
    discounts = wb.create_sheet("Discounts")
    discounts.append(["SKU", "Bulk discount"])
    discounts.append(["BOT-02", "5%"])
    discounts.append(["TEE-03", "8%"])
    wb.save(path)
    return [
        ("table", "What is the unit price of the steel bottle (USD)?", "18.9"),
        ("table", "What is the bulk discount for the cotton tee?", "8%"),
        ("structure", "On which sheet is the product 'Cotton tee' listed?", "Prices"),
    ]


def metrics_xlsx(path):
    wb = Workbook()
    ws = wb.active
    ws.title = "Weekly"
    ws.append(["Week", "Signups", "Churn", "Net"])
    for i, r in zip(range(2, 5), [("W1", 240, 18), ("W2", 265, 21), ("W3", 258, 19)]):
        ws.append(r)
        ws.cell(row=i, column=4, value=f"=B{i}-C{i}")
    wb.save(path)
    _cache_formula_values(path, {"Weekly": {"D2": 222, "D3": 244, "D4": 239}})
    return [
        ("table", "What is the Net value for week W2 (Signups minus Churn)?", "244"),
        ("table", "How many signups were recorded in week W1?", "240"),
        ("text", "Which week had the highest signups? Answer with the week label.", "W2"),
    ]


def headcount_xlsx(path):
    wb = Workbook()
    ws = wb.active
    ws.title = "Headcount"
    ws.append(["Team", "2025", "2026"])
    for r in [("Platform", 32, 38), ("Mobile", 18, 24), ("Data", 14, 19), ("QA", 9, 11)]:
        ws.append(r)
    wb.save(path)
    return [
        ("table", "What is the Platform headcount for 2026?", "38"),
        ("structure", "Which team grew from 32 to 38 people?", "Platform"),
        ("text", "Which team had the smallest 2026 headcount?", "QA"),
    ]


def shipments_xlsx(path):
    wb = Workbook()
    wb.remove(wb.active)
    inbound = wb.create_sheet("Inbound")
    inbound.append(["Shipment", "Origin", "Containers"])
    for r in [("SHP-501", "Rotterdam", 12), ("SHP-502", "Gdansk", 8), ("SHP-503", "Valencia", 15)]:
        inbound.append(r)
    outbound = wb.create_sheet("Outbound")
    outbound.append(["Shipment", "Destination", "Containers"])
    for r in [("SHP-601", "Oslo", 9), ("SHP-602", "Dublin", 14), ("SHP-603", "Riga", 6)]:
        outbound.append(r)
    wb.save(path)
    return [
        ("table", "How many containers arrived in shipment SHP-503?", "15"),
        ("table", "What is the destination of outbound shipment SHP-602?", "Dublin"),
        ("text", "Which inbound shipment originated from Gdansk?", "SHP-502"),
    ]


def tickets_xlsx(path):
    wb = Workbook()
    wb.remove(wb.active)
    for name, rows in {"April": [("S1", 3), ("S2", 27), ("S3", 118)],
                       "May": [("S1", 5), ("S2", 31), ("S3", 97)]}.items():
        ws = wb.create_sheet(name)
        ws.append(["Severity", "Count"])
        for r in rows:
            ws.append(r)
    wb.save(path)
    return [
        ("table", "How many S2 tickets were opened in May?", "31"),
        ("table", "How many S3 tickets were opened in April?", "118"),
        ("table", "How many S1 tickets were opened in May?", "5"),
    ]


def energy_xlsx(path):
    wb = Workbook()
    wb.remove(wb.active)
    for name, rows in {"Solar": [("April", 41), ("May", 58), ("June", 66)],
                       "Wind": [("April", 33), ("May", 29), ("June", 24)]}.items():
        ws = wb.create_sheet(name)
        ws.append(["Month", "Output MWh"])
        for r in rows:
            ws.append(r)
    wb.save(path)
    return [
        ("table", "On the Solar sheet, what was the output in June (MWh)?", "66"),
        ("table", "On the Wind sheet, what was the output in April (MWh)?", "33"),
        ("structure", "Which sheet shows the June figure of 24 MWh?", "Wind"),
    ]


def courses_xlsx(path):
    wb = Workbook()
    wb.remove(wb.active)
    courses = wb.create_sheet("Courses")
    courses.append(["Code", "Course", "Seats"])
    for r in [("CS-101", "Intro to Programming", 120), ("CS-205", "Databases", 80),
              ("CS-310", "Compilers", 45)]:
        courses.append(r)
    rooms = wb.create_sheet("Rooms")
    rooms.append(["Room", "Capacity"])
    for r in [("Hall A", 150), ("Hall B", 90), ("Lab 3", 40)]:
        rooms.append(r)
    wb.save(path)
    return [
        ("table", "How many seats does CS-205 Databases have?", "80"),
        ("table", "What is the capacity of Hall B?", "90"),
        ("structure", "Which sheet lists course codes?", "Courses"),
    ]


def fleet_xlsx(path):
    wb = Workbook()
    wb.remove(wb.active)
    vehicles = wb.create_sheet("Vehicles")
    vehicles.append(["Plate", "Type", "Range km"])
    for r in [("TR-782", "Van", 320), ("TR-905", "Truck", 480), ("TR-118", "Van", 290)]:
        vehicles.append(r)
    charges = wb.create_sheet("Charges")
    charges.append(["Plate", "Last charge"])
    for r in [("TR-782", "88%"), ("TR-905", "74%"), ("TR-118", "91%")]:
        charges.append(r)
    wb.save(path)
    return [
        ("table", "What is the driving range of plate TR-905 (km)?", "480"),
        ("table", "What was the last charge level of TR-118?", "91%"),
        ("text", "Which vehicle type is plate TR-782?", "Van"),
    ]


# --- new pptx documents --------------------------------------------------------

def q3_review_pptx(path):
    prs = Presentation()
    _slide_title(prs, "Q3 Business Review", "Finance and ops")
    s = _slide_pic(prs, "Revenue by region",
                   _bar_chart("Q3 revenue by region", [("North", 8), ("South", 5), ("EMEA", 7), ("APAC", 4)]),
                   "Bar chart")
    _notes(s, "Region detail is confidential until the board meeting on 2026-10-15.")
    _slide_table(prs, "Key numbers", ["Metric", "Q3"],
                 [("Gross margin", "61%"), ("Active accounts", "1240"), ("Churn", "2.3%")])
    prs.save(path)
    return [
        ("notes", "According to the speaker notes, when is the board meeting?", "2026-10-15"),
        ("image", "According to the revenue chart, which region had the highest Q3 revenue?", "North"),
        ("table", "What was the Q3 gross margin?", "61%"),
    ]


def product_launch_pptx(path):
    prs = Presentation()
    _slide_title(prs, "Launch Plan: Beacon 2.0", "Shipping March 2026")
    _slide_pic(prs, "Feature mix",
               _pie_chart("Feature mix", [("Automation", 45), ("Collaboration", 30),
                                          ("Insights", 15), ("Mobile", 10)]),
               "Pie chart")
    s = _slide_bullets(prs, "Milestones", ["Private beta: 2026-01-20", "Public launch: 2026-03-03"])
    _notes(s, "Remind the team: the beta NPS goal is 40.")
    prs.save(path)
    return [
        ("text", "When is the public launch of Beacon 2.0?", "2026-03-03"),
        ("notes", "According to the speaker notes, what is the beta NPS goal?", "40"),
        ("image", "According to the feature mix chart, what percentage is Automation?", "45"),
    ]


def security_brief_pptx(path):
    prs = Presentation()
    _slide_title(prs, "Security Brief: Q1", "Internal")
    s = _slide_table(prs, "Controls", ["Control", "Status"],
                     [("SSO rollout", "Done"), ("Device encryption", "92% coverage"),
                      ("Access review", "Scheduled")])
    _notes(s, "Device encryption number is fleet-wide, from the MDM report of 2026-01-08.")
    _slide_bullets(prs, "Incidents", ["No Sev1 incidents in Q1"])
    prs.save(path)
    return [
        ("text", "What is the status of the SSO rollout?", "Done"),
        ("table", "What percentage of devices have encryption enabled?", "92%"),
        ("notes", "According to the speaker notes, what is the date of the MDM report?", "2026-01-08"),
    ]


def retro_pptx(path):
    prs = Presentation()
    _slide_title(prs, "Sprint 42 Retro", "Platform team")
    _slide_bullets(prs, "What went well", ["Deploy time cut to 9 minutes", "Zero rollbacks"])
    s = _slide_pic(prs, "Deploy pipeline stages",
                   _diagram([("Build", "4 min"), ("Test", "11 min"),
                             ("Release", "2 min"), ("Verify", "3 min")]),
                   "Pipeline diagram")
    _notes(s, "Carry the flaky-test cleanup into sprint 43; owner Ravi.")
    prs.save(path)
    return [
        ("notes", "According to the speaker notes, who owns the flaky-test cleanup?", "Ravi"),
        ("text", "How long did deploys take after the improvement?", "9 minutes"),
        ("image", "According to the pipeline diagram, how long does the Test stage take?", "11"),
    ]


def roadmap_deck_pptx(path):
    prs = Presentation()
    _slide_title(prs, "Platform Roadmap H1 2026", "Planning preview")
    s = _slide_bullets(prs, "Workstreams", ["Multi-region: GA in April", "Billing v2: beta in May"])
    _notes(s, "April dates assume the migration dry run passes.")
    _slide_pic(prs, "Workstream owners",
               _org_chart([("Core", "Ipek Demir"), ("Infra", "Pavel Novak"), ("Billing", "Sara Idris")]),
               "Org chart")
    prs.save(path)
    return [
        ("image", "According to the owners chart, who leads the Billing workstream?", "Sara Idris"),
        ("text", "When is Multi-region planned to GA?", "April"),
        ("notes", "According to the speaker notes, what do the April dates assume passes?", "dry run"),
    ]


def sales_pitch_pptx(path):
    prs = Presentation()
    _slide_title(prs, "Pitch: Retail Analytics", "Prepared for Nordmark")
    _slide_pic(prs, "Implementation plan",
               _diagram([("Kickoff", "week 1"), ("Integration", "weeks 2-4"),
                         ("Pilot", "week 5"), ("Go-live", "week 8")], horizontal=True),
               "Implementation diagram")
    s = _slide_table(prs, "Pricing", ["Plan", "Annual (USD)"],
                     [("Starter", "4900"), ("Growth", "12900"), ("Enterprise", "custom")])
    _notes(s, "Enterprise pricing is quoted after the scoping call.")
    prs.save(path)
    return [
        ("image", "According to the implementation diagram, in which week is go-live?", "8"),
        ("table", "What is the annual price of the Growth plan?", "12900"),
        ("notes", "According to the speaker notes, when is Enterprise pricing quoted?", "scoping call"),
    ]


def training_deck_pptx(path):
    prs = Presentation()
    _slide_title(prs, "Customer Support Training", "Week 1")
    s = _slide_pic(prs, "Response targets",
                   _pic_table(["Priority", "First reply", "Resolution"],
                              [("P1", "15 min", "4 h"), ("P2", "1 h", "8 h"), ("P3", "4 h", "24 h")]),
                   "Response targets table")
    _notes(s, "Targets come from the December policy update; accounts are provisioned by IT "
              "within one business day.")
    _slide_bullets(prs, "Tools", ["Helpdesk: Zendesk", "Wiki: Confluence"])
    prs.save(path)
    return [
        ("notes", "According to the speaker notes, what do the response targets come from?", "December policy update"),
        ("image", "According to the response targets table, what is the first-reply target for P1?", "15 min"),
        ("text", "Which wiki does the support team use?", "Confluence"),
    ]


def board_update_pptx(path):
    prs = Presentation()
    _slide_title(prs, "Board Update: December", "CEO office")
    _slide_table(prs, "Hiring", ["Function", "Open roles"],
                 [("Engineering", "7"), ("Sales", "4"), ("Support", "3")])
    s = _slide_bullets(prs, "Outlook", ["ARR target for 2026: 8.4M"])
    _notes(s, "If Q4 lands above 8.1M, accelerate the hiring plan.")
    prs.save(path)
    return [
        ("table", "How many open roles are in Engineering?", "7"),
        ("notes", "According to the speaker notes, above what Q4 result should hiring accelerate?", "8.1M"),
        ("text", "What is the ARR target for 2026?", "8.4M"),
    ]


def workshop_pptx(path):
    prs = Presentation()
    _slide_title(prs, "Design Workshop: Onboarding Flows", "Facilitated by Studio North")
    _slide_bullets(prs, "Agenda", ["Warm-up (15 min)", "Sketching (30 min)", "Critique (25 min)"])
    _slide_pic(prs, "Sketch votes",
               _bar_chart("Sketch votes", [("A", 9), ("B", 14), ("C", 6), ("D", 11)]),
               "Bar chart")
    prs.save(path)
    return [
        ("structure", "How many agenda items are listed on the agenda slide? Answer with a number.", "3"),
        ("image", "According to the sketch votes chart, how many votes did sketch B receive?", "14"),
        ("text", "Who facilitated the workshop?", "Studio North"),
    ]


def handover_pptx(path):
    prs = Presentation()
    _slide_title(prs, "Handover: Billing Service", "From team Atlas to team Orion")
    _slide_bullets(prs, "Cutover", ["Read access moves on 2026-02-02", "Write access moves on 2026-02-16"])
    _slide_table(prs, "Contacts", ["Area", "Contact"],
                 [("On-call", "Orion rota"), ("Escalations", "Merve Tan"), ("Docs", "Confluence space BILL")])
    prs.save(path)
    return [
        ("text", "When does write access move?", "2026-02-16"),
        ("text", "Who is the escalation contact?", "Merve Tan"),
        ("table", "What is the Confluence space for billing docs?", "BILL"),
    ]


GENERATORS = {
    "spec.docx": spec_docx,
    "requirements.docx": requirements_docx,
    "sales.xlsx": sales_xlsx,
    "inventory.xlsx": inventory_xlsx,
    "deck.pptx": deck_pptx,
    "onboarding.docx": onboarding_docx,
    "policy.docx": policy_docx,
    "api.docx": api_docx,
    "budget.docx": budget_docx,
    "roadmap.docx": roadmap_docx,
    "hr.docx": hr_docx,
    "incident.docx": incident_docx,
    "sla.docx": sla_docx,
    "vendor.docx": vendor_docx,
    "training.docx": training_docx,
    "design.docx": design_docx,
    "charter.docx": charter_docx,
    "runbook.docx": runbook_docx,
    "survey.docx": survey_docx,
    "expenses.xlsx": expenses_xlsx,
    "payroll.xlsx": payroll_xlsx,
    "forecast.xlsx": forecast_xlsx,
    "pricing.xlsx": pricing_xlsx,
    "metrics.xlsx": metrics_xlsx,
    "headcount.xlsx": headcount_xlsx,
    "shipments.xlsx": shipments_xlsx,
    "tickets.xlsx": tickets_xlsx,
    "energy.xlsx": energy_xlsx,
    "courses.xlsx": courses_xlsx,
    "fleet.xlsx": fleet_xlsx,
    "q3_review.pptx": q3_review_pptx,
    "product_launch.pptx": product_launch_pptx,
    "security_brief.pptx": security_brief_pptx,
    "retro.pptx": retro_pptx,
    "roadmap_deck.pptx": roadmap_deck_pptx,
    "sales_pitch.pptx": sales_pitch_pptx,
    "training_deck.pptx": training_deck_pptx,
    "board_update.pptx": board_update_pptx,
    "workshop.pptx": workshop_pptx,
    "handover.pptx": handover_pptx,
}


def generate(out_dir):
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    answers = []
    for name, fn in GENERATORS.items():
        for i, (tag, q, a) in enumerate(fn(out / name)):
            answers.append({"doc": name, "id": f"{name}#{i}", "tag": tag, "question": q, "answer": a})
    (out / "answers.json").write_text(json.dumps(answers, indent=2), encoding="utf-8")
    return answers


if __name__ == "__main__":
    out = sys.argv[1] if len(sys.argv) > 1 else Path(__file__).resolve().parents[1] / "data"
    print(f"{len(generate(out))} questions -> {out}")
