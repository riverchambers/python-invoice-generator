#!/usr/bin/env python3
"""
Hourly Invoice Generator
Logs tasks by date with individual hourly rates.
Multiple tasks on the same date are grouped together.
"""

from reportlab.lib.pagesizes import letter
from reportlab.lib import colors
from reportlab.lib.units import inch
from reportlab.platypus import (
    SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle, HRFlowable
)
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.enums import TA_LEFT, TA_RIGHT, TA_CENTER
from reportlab.platypus import Flowable
from datetime import datetime, timedelta
from collections import defaultdict
import os

# ── Brand colors ──────────────────────────────────────────────────────────────
PRIMARY   = colors.HexColor("#1A1A2E")
ACCENT    = colors.HexColor("#E94560")
LIGHT_BG  = colors.HexColor("#F7F7F9")
DATE_BG   = colors.HexColor("#ECEEF8")
MID_GRAY  = colors.HexColor("#CCCCCC")
TEXT_DARK = colors.HexColor("#2D2D2D")
TEXT_MID  = colors.HexColor("#666666")
WHITE     = colors.white

# ── Styles ────────────────────────────────────────────────────────────────────
def make_styles():
    return {
        "company":       ParagraphStyle("company",  fontName="Helvetica-Bold",
                             fontSize=22, textColor=PRIMARY, leading=26),
        "tagline":       ParagraphStyle("tagline",  fontName="Helvetica",
                             fontSize=9,  textColor=TEXT_MID, leading=13),
        "label":         ParagraphStyle("label",    fontName="Helvetica-Bold",
                             fontSize=8,  textColor=TEXT_MID, spaceAfter=2, leading=11),
        "value":         ParagraphStyle("value",    fontName="Helvetica",
                             fontSize=10, textColor=TEXT_DARK, leading=14),
        "bold_val":      ParagraphStyle("bold_val", fontName="Helvetica-Bold",
                             fontSize=10, textColor=TEXT_DARK, leading=14),
        "invoice_title": ParagraphStyle("invoice_title", fontName="Helvetica-Bold",
                             fontSize=32, textColor=ACCENT, alignment=TA_RIGHT, leading=36),
        "inv_label":     ParagraphStyle("inv_label", fontName="Helvetica",
                             fontSize=8, textColor=TEXT_MID, alignment=TA_RIGHT, leading=12),
        "inv_value":     ParagraphStyle("inv_value", fontName="Helvetica-Bold",
                             fontSize=9, textColor=TEXT_DARK, alignment=TA_RIGHT, leading=13),
        "th":            ParagraphStyle("th", fontName="Helvetica-Bold",
                             fontSize=8, textColor=WHITE, leading=11),
        "date_cell":     ParagraphStyle("date_cell", fontName="Helvetica-Bold",
                             fontSize=9, textColor=PRIMARY, leading=13),
        "date_total":    ParagraphStyle("date_total", fontName="Helvetica-Bold",
                             fontSize=9, textColor=ACCENT, alignment=TA_RIGHT, leading=13),
        "task":          ParagraphStyle("task", fontName="Helvetica",
                             fontSize=9, textColor=TEXT_DARK, leading=13),
        "task_rate_tag": ParagraphStyle("task_rate_tag", fontName="Helvetica-Bold",
                             fontSize=7, textColor=ACCENT, leading=11),
        "task_r":        ParagraphStyle("task_r", fontName="Helvetica",
                             fontSize=9, textColor=TEXT_DARK, alignment=TA_RIGHT, leading=13),
        "task_amt":      ParagraphStyle("task_amt", fontName="Helvetica-Bold",
                             fontSize=9, textColor=TEXT_DARK, alignment=TA_RIGHT, leading=13),
        "tot_lbl_sm":    ParagraphStyle("tot_lbl_sm", fontName="Helvetica",
                             fontSize=9, textColor=TEXT_MID, alignment=TA_RIGHT),
        "tot_val_sm":    ParagraphStyle("tot_val_sm", fontName="Helvetica-Bold",
                             fontSize=9, textColor=TEXT_DARK, alignment=TA_RIGHT),
        "total_lbl":     ParagraphStyle("total_lbl", fontName="Helvetica-Bold",
                             fontSize=11, textColor=PRIMARY, alignment=TA_RIGHT, leading=15),
        "total_val":     ParagraphStyle("total_val", fontName="Helvetica-Bold",
                             fontSize=14, textColor=ACCENT, alignment=TA_RIGHT, leading=18),
        "note":          ParagraphStyle("note", fontName="Helvetica",
                             fontSize=9, textColor=TEXT_MID, leading=13),
        "footer":        ParagraphStyle("footer", fontName="Helvetica",
                             fontSize=8, textColor=TEXT_MID, alignment=TA_CENTER, leading=11),
    }

class ColorBar(Flowable):
    def __init__(self, width, height, color):
        super().__init__()
        self.bar_width  = width
        self.bar_height = height
        self.color      = color
    def wrap(self, *args):
        return self.bar_width, self.bar_height
    def draw(self):
        self.canv.setFillColor(self.color)
        self.canv.rect(0, 0, self.bar_width, self.bar_height, fill=1, stroke=0)

# ── Input helpers ─────────────────────────────────────────────────────────────
def ask(prompt, default=None):
    suffix = f" [{default}]" if default else ""
    val = input(f"{prompt}{suffix}: ").strip()
    return val if val else (default or "")

def ask_float(prompt, default="0"):
    while True:
        raw = ask(prompt, default)
        try:
            return float(raw)
        except ValueError:
            print("  Please enter a valid number.")

def parse_date(raw):
    for fmt in ("%m/%d/%Y", "%m/%d/%y", "%m-%d-%Y", "%Y-%m-%d",
                "%B %d, %Y", "%b %d, %Y", "%b %d %Y", "%B %d %Y", "%m/%d"):
        try:
            d = datetime.strptime(raw, fmt)
            if fmt == "%m/%d":
                d = d.replace(year=datetime.today().year)
            return d
        except ValueError:
            pass
    return None

def fmt_date(d):
    return d.strftime("%B %d, %Y")

def sort_key(date_str):
    return parse_date(date_str) or datetime.min

# ── Data collection ───────────────────────────────────────────────────────────
def collect_data():
    print("\n" + "="*52)
    print("  HOURLY INVOICE GENERATOR")
    print("="*52)

    print("\n-- YOUR BUSINESS -----------------------------------------")
    biz_name    = ask("Business / your name")
    biz_tagline = ask("Tagline or industry (optional)", "")
    biz_addr    = ask("Address")
    biz_email   = ask("Email")
    biz_phone   = ask("Phone (optional)", "")
    biz_web     = ask("Website (optional)", "")

    print("\n-- INVOICE DETAILS ----------------------------------------")
    today      = datetime.today()
    inv_number = ask("Invoice #", f"INV-{today.strftime('%Y%m%d')}-001")
    inv_date   = ask("Invoice date", fmt_date(today))
    due_days   = ask("Payment due in (days)", "30")
    try:
        due_date = fmt_date(today + timedelta(days=int(due_days)))
    except Exception:
        due_date = ""
    due_date = ask("Due date", due_date)

    print("\n-- CLIENT / BILL TO ----------------------------------------")
    cli_name  = ask("Client name / company")
    cli_addr  = ask("Client address")
    cli_email = ask("Client email (optional)", "")

    print("\n-- WORK LOG ------------------------------------------------")
    print("  Enter each task. Press Enter on date prompt when done.")
    print("  Accepted formats: 5/7  or  5/7/2026  or  May 7 2026\n")

    entries = []
    idx = 1
    while True:
        raw_date = ask(f"  Entry {idx} -- Date (Enter to finish)", "")
        if not raw_date:
            if not entries:
                print("  Add at least one entry.")
                continue
            break
        parsed = parse_date(raw_date)
        if not parsed:
            print("  Could not read that date. Try MM/DD or MM/DD/YYYY.")
            continue
        date_str = fmt_date(parsed)

        task  = ask(f"  Entry {idx} -- Task description")
        hours = ask_float(f"  Entry {idx} -- Hours", "1")
        rate  = ask_float(f"  Entry {idx} -- Hourly rate ($)", "0")
        entries.append({"date_str": date_str, "task": task,
                        "hours": hours, "rate": rate})
        print()
        idx += 1

    print("\n-- TAX & DISCOUNT ------------------------------------------")
    tax_rate = ask_float("Tax rate % (0 for none)", "0")
    discount = ask_float("Discount $ (0 for none)", "0")

    print("\n-- NOTES / PAYMENT TERMS -----------------------------------")
    notes = ask("Notes / payment instructions",
                "Thank you! Payment is due within the terms stated above.")

    return {
        "biz_name": biz_name, "biz_tagline": biz_tagline,
        "biz_addr": biz_addr, "biz_email": biz_email,
        "biz_phone": biz_phone, "biz_web": biz_web,
        "inv_number": inv_number, "inv_date": inv_date, "due_date": due_date,
        "cli_name": cli_name, "cli_addr": cli_addr, "cli_email": cli_email,
        "entries": entries,
        "tax_rate": tax_rate, "discount": discount, "notes": notes,
    }

# ── PDF builder ───────────────────────────────────────────────────────────────
def build_pdf(data, out_path):
    S   = make_styles()
    doc = SimpleDocTemplate(
        out_path, pagesize=letter,
        leftMargin=0.65*inch, rightMargin=0.65*inch,
        topMargin=0.5*inch,   bottomMargin=0.65*inch,
    )
    W     = letter[0] - 1.3*inch
    story = []

    # Accent bar
    story.append(ColorBar(W, 6, ACCENT))
    story.append(Spacer(1, 14))

    # Header
    biz_block = [Paragraph(data["biz_name"], S["company"])]
    if data["biz_tagline"]:
        biz_block.append(Paragraph(data["biz_tagline"], S["tagline"]))
    biz_block.append(Spacer(1, 4))
    for line in [data["biz_addr"], data["biz_email"],
                 data["biz_phone"], data["biz_web"]]:
        if line:
            biz_block.append(Paragraph(line, S["value"]))

    inv_block = [
        Paragraph("INVOICE", S["invoice_title"]),
        Spacer(1, 6),
        Paragraph("INVOICE NO.",      S["inv_label"]),
        Paragraph(data["inv_number"], S["inv_value"]),
        Spacer(1, 4),
        Paragraph("DATE",             S["inv_label"]),
        Paragraph(data["inv_date"],   S["inv_value"]),
        Spacer(1, 4),
        Paragraph("DUE DATE",         S["inv_label"]),
        Paragraph(data["due_date"],   S["inv_value"]),
    ]

    hdr = Table([[biz_block, inv_block]], colWidths=[W*0.55, W*0.45])
    hdr.setStyle(TableStyle([
        ("VALIGN",       (0,0), (-1,-1), "TOP"),
        ("LEFTPADDING",  (0,0), (-1,-1), 0),
        ("RIGHTPADDING", (0,0), (-1,-1), 0),
    ]))
    story.append(hdr)
    story.append(Spacer(1, 18))
    story.append(HRFlowable(width="100%", thickness=1, color=MID_GRAY))
    story.append(Spacer(1, 14))

    # Bill To
    story.append(Paragraph("BILL TO", S["label"]))
    story.append(Paragraph(data["cli_name"], S["bold_val"]))
    story.append(Paragraph(data["cli_addr"], S["value"]))
    if data["cli_email"]:
        story.append(Paragraph(data["cli_email"], S["value"]))
    story.append(Spacer(1, 22))

    # Work log table
    # Columns: DATE / TASK  |  HRS  |  RATE/HR  |  AMOUNT
    CW = [W*0.46, W*0.12, W*0.19, W*0.23]

    rows   = []
    styles = []

    # Header row
    rows.append([
        Paragraph("DATE / TASK", S["th"]),
        Paragraph("HRS",         S["th"]),
        Paragraph("RATE/HR",     S["th"]),
        Paragraph("AMOUNT",      S["th"]),
    ])

    # Group by date, sorted chronologically
    grouped  = defaultdict(list)
    for e in data["entries"]:
        grouped[e["date_str"]].append(e)
    grouped  = dict(sorted(grouped.items(), key=lambda x: sort_key(x[0])))

    subtotal = 0.0
    ri       = 1   # row index (0 = header)

    for date_str, tasks in grouped.items():
        day_total = sum(t["hours"] * t["rate"] for t in tasks)
        subtotal += day_total

        # Date banner row
        rows.append([
            Paragraph(date_str,            S["date_cell"]),
            Paragraph("",                  S["date_cell"]),
            Paragraph("",                  S["date_cell"]),
            Paragraph(f"${day_total:,.2f}", S["date_total"]),
        ])
        styles += [
            ("BACKGROUND",    (0, ri), (-1, ri), DATE_BG),
            ("LINEABOVE",     (0, ri), (-1, ri), 1.2, PRIMARY),
            ("TOPPADDING",    (0, ri), (-1, ri), 7),
            ("BOTTOMPADDING", (0, ri), (-1, ri), 7),
            ("LEFTPADDING",   (0, ri), (0,  ri), 10),
            ("RIGHTPADDING",  (-1,ri), (-1, ri), 10),
        ]
        ri += 1

        # Detect mixed rates within this date
        unique_rates = set(t["rate"] for t in tasks)
        mixed_rates  = len(unique_rates) > 1

        for i, t in enumerate(tasks):
            amt = t["hours"] * t["rate"]
            bg  = WHITE if i % 2 == 0 else LIGHT_BG

            # Build task description cell
            task_cell = [Paragraph(f"    {t['task']}", S["task"])]
            if mixed_rates:
                # Show a rate badge so different pay rates are obvious
                task_cell.append(
                    Paragraph(f"    [ ${t['rate']:,.2f}/hr ]", S["task_rate_tag"])
                )

            rows.append([
                task_cell,
                Paragraph(f"{t['hours']:g}",      S["task_r"]),
                Paragraph(f"${t['rate']:,.2f}",   S["task_r"]),
                Paragraph(f"${amt:,.2f}",         S["task_amt"]),
            ])
            styles += [
                ("BACKGROUND",    (0, ri), (-1, ri), bg),
                ("TOPPADDING",    (0, ri), (-1, ri), 6),
                ("BOTTOMPADDING", (0, ri), (-1, ri), 6),
                ("LEFTPADDING",   (0, ri), (0,  ri), 10),
                ("RIGHTPADDING",  (-1,ri), (-1, ri), 10),
            ]
            ri += 1

    base_style = [
        ("BACKGROUND",    (0,0),  (-1,0),  PRIMARY),
        ("TEXTCOLOR",     (0,0),  (-1,0),  WHITE),
        ("TOPPADDING",    (0,0),  (-1,0),  8),
        ("BOTTOMPADDING", (0,0),  (-1,0),  8),
        ("LEFTPADDING",   (0,0),  (0, 0),  10),
        ("RIGHTPADDING",  (-1,0), (-1, 0), 10),
        ("FONTSIZE",      (0,0),  (-1,-1), 9),
        ("ALIGN",         (1,0),  (-1,-1), "RIGHT"),
        ("GRID",          (0,0),  (-1,-1), 0.3, MID_GRAY),
        ("VALIGN",        (0,0),  (-1,-1), "MIDDLE"),
    ]

    work_table = Table(rows, colWidths=CW, repeatRows=1)
    work_table.setStyle(TableStyle(base_style + styles))
    story.append(work_table)
    story.append(Spacer(1, 16))

    # Totals
    discount = data["discount"]
    tax_rate = data["tax_rate"]
    taxable  = subtotal - discount
    tax_amt  = taxable * (tax_rate / 100)
    total    = taxable + tax_amt

    tot_rows = [("Subtotal", f"${subtotal:,.2f}", False)]
    if discount:
        tot_rows.append(("Discount", f"-${discount:,.2f}", False))
    if tax_rate:
        tot_rows.append((f"Tax ({tax_rate:g}%)", f"${tax_amt:,.2f}", False))
    tot_rows.append(("TOTAL DUE", f"${total:,.2f}", True))

    styled_tot = []
    for lbl, val, is_total in tot_rows:
        ls = S["total_lbl"] if is_total else S["tot_lbl_sm"]
        vs = S["total_val"] if is_total else S["tot_val_sm"]
        styled_tot.append([Paragraph(lbl, ls), Paragraph(val, vs)])

    tr = len(styled_tot)
    tot_table = Table(styled_tot, colWidths=[W*0.76, W*0.24])
    tot_table.setStyle(TableStyle([
        ("ALIGN",         (0,0),     (-1,-1),   "RIGHT"),
        ("LEFTPADDING",   (0,0),     (-1,-1),   6),
        ("RIGHTPADDING",  (0,0),     (-1,-1),   0),
        ("TOPPADDING",    (0,0),     (-1,-1),   5),
        ("BOTTOMPADDING", (0,0),     (-1,-1),   5),
        ("LINEABOVE",     (0,tr-1),  (-1,tr-1), 1.5, ACCENT),
        ("BACKGROUND",    (0,tr-1),  (-1,tr-1), LIGHT_BG),
    ]))
    story.append(tot_table)
    story.append(Spacer(1, 24))

    # Notes
    if data["notes"]:
        story.append(HRFlowable(width="100%", thickness=0.5, color=MID_GRAY))
        story.append(Spacer(1, 8))
        story.append(Paragraph("NOTES & PAYMENT TERMS", S["label"]))
        story.append(Spacer(1, 3))
        story.append(Paragraph(data["notes"], S["note"]))
        story.append(Spacer(1, 16))

    # Footer
    story.append(HRFlowable(width="100%", thickness=0.5, color=MID_GRAY))
    story.append(Spacer(1, 8))
    story.append(ColorBar(W, 4, ACCENT))
    story.append(Spacer(1, 6))
    footer_parts = [p for p in [data["biz_name"], data["biz_email"], data["biz_phone"]] if p]
    story.append(Paragraph("  ·  ".join(footer_parts), S["footer"]))

    doc.build(story)

# ── Entry point ───────────────────────────────────────────────────────────────
def main():
    data = collect_data()

    print("\n-- OUTPUT --------------------------------------------------")
    default_name = f"invoice_{data['inv_number'].replace(' ','_')}.pdf"
    out_file = ask("Save PDF as", default_name)
    if not out_file.endswith(".pdf"):
        out_file += ".pdf"

    build_pdf(data, out_file)
    print(f"\nDone! Invoice saved to: {os.path.abspath(out_file)}\n")

if __name__ == "__main__":
    main()
    