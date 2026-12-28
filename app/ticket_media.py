"""Real QR code (SVG) and downloadable PDF Electronic Reservation Slip (ERS) generator."""

from __future__ import annotations

import io
from typing import Any

import qrcode
import qrcode.image.svg
from reportlab.graphics import renderPDF
from reportlab.graphics.barcode.qr import QrCodeWidget
from reportlab.graphics.shapes import Drawing
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle


def build_qr_payload(booking: dict[str, Any]) -> str:
    """Compact human-readable & machine-scannable e-ticket verification payload."""
    pax_summary = "; ".join(
        f"{p['passenger_name']} ({p['status']}"
        + (f" {p['coach']}-{p['seat_number']}/{p['berth_type']}" if p.get("coach") and p.get("seat_number") else "")
        + ")"
        for p in booking.get("passengers", [])
    )
    return (
        f"RAILSYNC ERS\n"
        f"PNR: {booking['pnr']}\n"
        f"Train: {booking['train']['train_number']} {booking['train']['name']}\n"
        f"Route: {booking['from_station_code']} -> {booking['to_station_code']}\n"
        f"Date: {booking['journey_date']} | Class: {booking['class_code']}\n"
        f"Status: {booking['status']} | Fare: INR {booking['total_fare']:.2f}\n"
        f"Pax: {pax_summary}"
    )


def generate_qr_svg(booking: dict[str, Any]) -> bytes:
    """Return a crisp SVG QR code for embedding directly on the e-ticket page."""
    qr = qrcode.QRCode(
        version=None,
        error_correction=qrcode.constants.ERROR_CORRECT_M,
        box_size=8,
        border=2,
    )
    qr.add_data(build_qr_payload(booking))
    qr.make(fit=True)
    img = qr.make_image(image_factory=qrcode.image.svg.SvgPathImage)
    buf = io.BytesIO()
    img.save(buf)
    return buf.getvalue()


def generate_ticket_pdf(booking: dict[str, Any], chart_info: dict[str, Any]) -> bytes:
    """Generate a real IRCTC-style Electronic Reservation Slip (ERS) PDF with scannable QR code."""
    buf = io.BytesIO()
    doc = SimpleDocTemplate(
        buf,
        pagesize=A4,
        leftMargin=16 * mm,
        rightMargin=16 * mm,
        topMargin=14 * mm,
        bottomMargin=14 * mm,
        title=f"RailSync E-Ticket {booking['pnr']}",
    )

    styles = getSampleStyleSheet()
    navy = colors.HexColor("#0F172A")
    blue = colors.HexColor("#1D4ED8")
    light_bg = colors.HexColor("#F1F5F9")
    border_c = colors.HexColor("#CBD5E1")
    green = colors.HexColor("#059669")
    red = colors.HexColor("#DC2626")

    h1 = ParagraphStyle("H1", parent=styles["Heading1"], textColor=colors.white, fontSize=18, leading=22, spaceAfter=2)
    sub_w = ParagraphStyle("SubW", parent=styles["Normal"], textColor=colors.HexColor("#BFDBFE"), fontSize=9.5)
    label_s = ParagraphStyle("Label", parent=styles["Normal"], textColor=colors.HexColor("#64748B"), fontSize=8, leading=10)
    val_s = ParagraphStyle("Val", parent=styles["Normal"], textColor=navy, fontSize=10.5, leading=13)
    sec_s = ParagraphStyle("Sec", parent=styles["Heading3"], textColor=navy, fontSize=11, spaceBefore=12, spaceAfter=6)

    elements = []

    # Header Banner
    banner = Table(
        [[
            [Paragraph("RailSync — Electronic Reservation Slip (ERS)", h1), Paragraph(f"Official E-Ticket · Payment Ref: {booking['payment_ref']}", sub_w)],
            Paragraph(f"<font size=8 color='#93C5FD'>PNR NUMBER</font><br/><font size=18 color='#FFFFFF'><b>{booking['pnr']}</b></font>", styles["Normal"]),
        ]],
        colWidths=[122 * mm, 56 * mm],
    )
    banner.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, -1), navy),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("ALIGN", (1, 0), (1, 0), "RIGHT"),
        ("TOPPADDING", (0, 0), (-1, -1), 12),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 12),
        ("LEFTPADDING", (0, 0), (-1, -1), 14),
        ("RIGHTPADDING", (0, 0), (-1, -1), 14),
    ]))
    elements.append(banner)
    elements.append(Spacer(1, 10))

    # QR + Journey Summary
    qr_widget = QrCodeWidget(build_qr_payload(booking))
    bounds = qr_widget.getBounds()
    w = bounds[2] - bounds[0]
    h = bounds[3] - bounds[1]
    qr_size = 34 * mm
    d = Drawing(qr_size, qr_size, transform=[qr_size / w, 0, 0, qr_size / h, 0, 0])
    d.add(qr_widget)

    from_dep = booking["from_stop"]["departure_time"] if booking.get("from_stop") else ""
    to_arr = booking["to_stop"]["arrival_time"] if booking.get("to_stop") else ""
    from_pf = booking["from_stop"]["platform"] if booking.get("from_stop") else "1"
    to_pf = booking["to_stop"]["platform"] if booking.get("to_stop") else "1"

    summary_data = [
        [
            Paragraph("TRAIN", label_s),
            Paragraph("CLASS / DISTANCE", label_s),
            Paragraph("BOOKING STATUS", label_s),
            d,
        ],
        [
            Paragraph(f"<b>{booking['train']['train_number']}</b><br/>{booking['train']['name']}", val_s),
            Paragraph(f"<b>{booking['class_code']}</b> ({booking['class_name']})<br/>{booking['distance_km']} km · {booking['duration_formatted']}", val_s),
            Paragraph(f"<b>{booking['status']}</b><br/><font size=8 color='#475569'>{chart_info['label']}</font>", val_s),
            "",
        ],
        [
            Paragraph(f"<b>BOARDING: {booking['from_station']['name']} ({booking['from_station_code']})</b><br/>{booking['journey_date']} · {from_dep} · PF {from_pf}", val_s),
            Paragraph(f"<b>TO: {booking['to_station']['name']} ({booking['to_station_code']})</b><br/>{booking['arrival_datetime'][:10]} · {to_arr} · PF {to_pf}", val_s),
            Paragraph(f"<b>CONTACT</b><br/><font size=8.5>{booking['contact_email']}<br/>{booking['contact_phone']}</font>", val_s),
            "",
        ],
    ]
    summary_tbl = Table(summary_data, colWidths=[52 * mm, 48 * mm, 40 * mm, 38 * mm])
    summary_tbl.setStyle(TableStyle([
        ("SPAN", (3, 0), (3, 2)),
        ("BACKGROUND", (0, 0), (-1, -1), light_bg),
        ("BOX", (0, 0), (-1, -1), 0.75, border_c),
        ("INNERGRID", (0, 0), (2, 2), 0.4, border_c),
        ("ALIGN", (3, 0), (3, 2), "CENTER"),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("TOPPADDING", (0, 0), (-1, -1), 6),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
        ("LEFTPADDING", (0, 0), (-1, -1), 8),
        ("RIGHTPADDING", (0, 0), (-1, -1), 8),
    ]))
    elements.append(summary_tbl)

    # Passenger Table
    elements.append(Paragraph("Passenger Details", sec_s))
    pax_rows = [["#", "Passenger Name", "Age / Gender", "Status", "Coach / Berth", "Fare (INR)", "Refund (INR)"]]
    for idx, p in enumerate(booking["passengers"], start=1):
        berth = "—" if p["status"] == "CANCELLED" else (f"{p['coach']}-{p['seat_number']} ({p['berth_type']})" if p.get("coach") and p.get("seat_number") else "Queue")
        pax_rows.append([
            str(idx),
            p["passenger_name"],
            f"{p['age']} / {p['gender']}",
            p["status"],
            berth,
            f"{p['fare']:,.2f}",
            f"{p['refund_amount']:,.2f}" if p["refund_amount"] > 0 else "—",
        ])

    pax_tbl = Table(pax_rows, colWidths=[9 * mm, 50 * mm, 26 * mm, 25 * mm, 28 * mm, 20 * mm, 20 * mm])
    pax_tbl.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), blue),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
        ("FONTSIZE", (0, 0), (-1, -1), 8.5),
        ("ALIGN", (5, 0), (-1, -1), "RIGHT"),
        ("GRID", (0, 0), (-1, -1), 0.4, border_c),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, light_bg]),
        ("TOPPADDING", (0, 0), (-1, -1), 6),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
    ]))
    elements.append(pax_tbl)

    # Fare Breakdown
    elements.append(Paragraph("Payment & Fare Summary", sec_s))
    fare_rows = [
        ["Base Fare", f"INR {booking['base_fare_total']:,.2f}", "Total Paid", f"INR {booking['total_fare']:,.2f}"],
        ["Reservation & Superfast", f"INR {booking['charges_total']:,.2f}", "Refunded Amount", f"INR {booking['refunded_amount']:,.2f}"],
        ["GST", f"INR {booking['gst_total']:,.2f}", "Net Fare", f"INR {max(0.0, booking['total_fare'] - booking['refunded_amount']):,.2f}"],
    ]
    fare_tbl = Table(fare_rows, colWidths=[45 * mm, 44 * mm, 45 * mm, 44 * mm])
    fare_tbl.setStyle(TableStyle([
        ("GRID", (0, 0), (-1, -1), 0.4, border_c),
        ("FONTSIZE", (0, 0), (-1, -1), 8.5),
        ("FONTNAME", (2, 0), (2, -1), "Helvetica-Bold"),
        ("TEXTCOLOR", (3, 1), (3, 1), green if booking["refunded_amount"] > 0 else navy),
        ("ALIGN", (1, 0), (1, -1), "RIGHT"),
        ("ALIGN", (3, 0), (3, -1), "RIGHT"),
        ("BACKGROUND", (0, 0), (-1, -1), colors.white),
        ("TOPPADDING", (0, 0), (-1, -1), 5),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
    ]))
    elements.append(fare_tbl)

    # Refunds (if any)
    if booking.get("refunds"):
        elements.append(Paragraph("Refund Transactions", sec_s))
        ref_rows = [["Refund Ref", "Policy Applied", "Fee (INR)", "Refunded (INR)"]]
        for r in booking["refunds"]:
            ref_rows.append([
                r["refund_ref"],
                r["policy_applied"],
                f"-{r['deduction_amount']:,.2f}",
                f"{r['refund_amount']:,.2f}",
            ])
        ref_tbl = Table(ref_rows, colWidths=[34 * mm, 98 * mm, 22 * mm, 24 * mm])
        ref_tbl.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, 0), navy),
            ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
            ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
            ("FONTSIZE", (0, 0), (-1, -1), 8),
            ("TEXTCOLOR", (2, 1), (2, -1), red),
            ("TEXTCOLOR", (3, 1), (3, -1), green),
            ("ALIGN", (2, 0), (-1, -1), "RIGHT"),
            ("GRID", (0, 0), (-1, -1), 0.4, border_c),
            ("TOPPADDING", (0, 0), (-1, -1), 5),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
        ]))
        elements.append(ref_tbl)

    elements.append(Spacer(1, 16))
    elements.append(Paragraph(
        "<font size=8 color='#64748B'>Generated by RailSync Railway Reservation System. "
        "Scan the QR code above to verify PNR details. For cancellations, visit /bookings or /refund-calculator. "
        "Note: This is a demonstration Electronic Reservation Slip issued by RailSync.</font>",
        styles["Normal"],
    ))

    doc.build(elements)
    return buf.getvalue()
