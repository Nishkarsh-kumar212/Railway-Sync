"""Optional SMTP email notifications for e-tickets and cancellation refund receipts."""

from __future__ import annotations

import logging
import smtplib
from email.message import EmailMessage
from typing import Any

from app import config

logger = logging.getLogger("railsync.email")


def is_smtp_configured() -> bool:
    return bool(config.SMTP_HOST and config.SMTP_USER and config.SMTP_PASS)


def _send_html_email(to_email: str, subject: str, html_body: str, text_body: str) -> bool:
    if not is_smtp_configured() or not to_email:
        return False
    try:
        msg = EmailMessage()
        msg["From"] = config.SMTP_FROM
        msg["To"] = to_email
        msg["Subject"] = subject
        msg.set_content(text_body)
        msg.add_alternative(html_body, subtype="html")

        with smtplib.SMTP(config.SMTP_HOST, config.SMTP_PORT, timeout=8) as server:
            if config.SMTP_USE_TLS:
                server.starttls()
            server.login(config.SMTP_USER, config.SMTP_PASS)
            server.send_message(msg)
        return True
    except Exception as exc:
        logger.warning("Email notification failed for %s: %s", to_email, exc)
        return False


def send_booking_confirmation(booking: dict[str, Any]) -> bool:
    pax_lines = "".join(
        f"<li><b>{p['passenger_name']}</b> — {p['status']}"
        + (f" ({p['coach']}-{p['seat_number']} {p['berth_type']})" if p.get("coach") and p.get("seat_number") else "")
        + f" · ₹{p['fare']:,.2f}</li>"
        for p in booking["passengers"]
    )
    subject = f"RailSync E-Ticket Confirmed — PNR {booking['pnr']}"
    text = (
        f"Your RailSync ticket is confirmed!\n"
        f"PNR: {booking['pnr']}\n"
        f"Train: {booking['train']['train_number']} {booking['train']['name']}\n"
        f"Route: {booking['from_station_code']} -> {booking['to_station_code']} on {booking['journey_date']}\n"
        f"Class: {booking['class_code']} | Total Fare: INR {booking['total_fare']:,.2f}\n"
    )
    html = f"""
    <div style="font-family:Arial,sans-serif;max-width:600px;margin:auto;border:1px solid #e2e8f0;border-radius:12px;overflow:hidden">
      <div style="background:#0f172a;color:#fff;padding:18px 22px">
        <div style="font-size:11px;color:#93c5fd;text-transform:uppercase">Booking Confirmed</div>
        <div style="font-size:24px;font-weight:800;letter-spacing:2px">PNR {booking['pnr']}</div>
      </div>
      <div style="padding:20px 22px;color:#0f172a">
        <p><b>{booking['train']['train_number']} · {booking['train']['name']}</b></p>
        <p>{booking['from_station']['name']} ({booking['from_station_code']}) &rarr; {booking['to_station']['name']} ({booking['to_station_code']})</p>
        <p>Journey Date: <b>{booking['journey_date']}</b> · Class: <b>{booking['class_code']}</b> · Total Paid: <b>₹{booking['total_fare']:,.2f}</b></p>
        <ul>{pax_lines}</ul>
        <p style="font-size:12px;color:#64748b">Payment Ref: {booking['payment_ref']}</p>
      </div>
    </div>
    """
    return _send_html_email(booking["contact_email"], subject, html, text)


def send_cancellation_receipt(booking: dict[str, Any], total_refund: float, total_deduction: float) -> bool:
    subject = f"RailSync Refund Receipt — PNR {booking['pnr']} (₹{total_refund:,.2f})"
    text = (
        f"Cancellation processed for PNR {booking['pnr']}.\n"
        f"Deduction: INR {total_deduction:,.2f}\n"
        f"Net Refund: INR {total_refund:,.2f}\n"
        f"Status: {booking['status']}\n"
    )
    html = f"""
    <div style="font-family:Arial,sans-serif;max-width:600px;margin:auto;border:1px solid #e2e8f0;border-radius:12px;overflow:hidden">
      <div style="background:#0f172a;color:#fff;padding:18px 22px">
        <div style="font-size:11px;color:#fca5a5;text-transform:uppercase">Cancellation &amp; Refund Receipt</div>
        <div style="font-size:22px;font-weight:800">PNR {booking['pnr']}</div>
      </div>
      <div style="padding:20px 22px;color:#0f172a">
        <p>Your cancellation for <b>{booking['train']['train_number']} {booking['train']['name']}</b> ({booking['from_station_code']} &rarr; {booking['to_station_code']}) has been processed.</p>
        <p>Deduction: <b style="color:#dc2626">-₹{total_deduction:,.2f}</b></p>
        <p style="font-size:18px">Net Refund Issued: <b style="color:#059669">₹{total_refund:,.2f}</b></p>
        <p style="font-size:12px;color:#64748b">Current Ticket Status: {booking['status']}</p>
      </div>
    </div>
    """
    return _send_html_email(booking["contact_email"], subject, html, text)
