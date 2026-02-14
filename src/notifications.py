"""
Notification system for scanner pipeline alerts.

Supports Slack webhook and email (via SMTP). Falls back gracefully if neither is configured.
"""

import os
import json
import logging
import smtplib
from email.mime.text import MIMEText

import requests
from dotenv import load_dotenv

load_dotenv()

logger = logging.getLogger(__name__)

SLACK_WEBHOOK_URL = os.getenv("SLACK_WEBHOOK_URL")
EMAIL_SMTP_HOST = os.getenv("EMAIL_SMTP_HOST")
EMAIL_SMTP_PORT = int(os.getenv("EMAIL_SMTP_PORT", "587"))
EMAIL_SMTP_USER = os.getenv("EMAIL_SMTP_USER")
EMAIL_SMTP_PASS = os.getenv("EMAIL_SMTP_PASS")
EMAIL_TO = os.getenv("EMAIL_NOTIFICATION_TO")


# --------------------------------------------------------------------------- #
# Slack                                                                        #
# --------------------------------------------------------------------------- #

def send_slack(message):
    """Send a message to Slack via webhook.

    Returns True on success, False on failure or if not configured.
    """
    if not SLACK_WEBHOOK_URL:
        logger.warning("SLACK_WEBHOOK_URL not set, skipping Slack notification")
        return False

    try:
        resp = requests.post(
            SLACK_WEBHOOK_URL,
            json={"text": message},
            timeout=10,
        )
        resp.raise_for_status()
        logger.info("Slack notification sent")
        return True
    except Exception as e:
        logger.error(f"Slack notification failed: {e}")
        return False


# --------------------------------------------------------------------------- #
# Email                                                                        #
# --------------------------------------------------------------------------- #

def send_email(subject, body):
    """Send an email notification via SMTP.

    Returns True on success, False on failure or if not configured.
    """
    if not all([EMAIL_SMTP_HOST, EMAIL_SMTP_USER, EMAIL_SMTP_PASS, EMAIL_TO]):
        logger.warning("Email SMTP not fully configured, skipping email notification")
        return False

    msg = MIMEText(body)
    msg["Subject"] = subject
    msg["From"] = EMAIL_SMTP_USER
    msg["To"] = EMAIL_TO

    try:
        with smtplib.SMTP(EMAIL_SMTP_HOST, EMAIL_SMTP_PORT) as server:
            server.starttls()
            server.login(EMAIL_SMTP_USER, EMAIL_SMTP_PASS)
            server.send_message(msg)
        logger.info(f"Email notification sent to {EMAIL_TO}")
        return True
    except Exception as e:
        logger.error(f"Email notification failed: {e}")
        return False


# --------------------------------------------------------------------------- #
# Unified notify                                                               #
# --------------------------------------------------------------------------- #

def notify(message, subject=None):
    """Send notification via all configured channels.

    Tries Slack and email. Logs to console as fallback if neither is configured.

    Args:
        message: Notification body text.
        subject: Email subject (Slack ignores this). Defaults to first line of message.
    """
    subject = subject or message.split("\n")[0][:80]

    slack_ok = send_slack(message)
    email_ok = send_email(subject, message)

    if not slack_ok and not email_ok:
        logger.info(f"[NOTIFICATION] {message}")

    return slack_ok or email_ok


# --------------------------------------------------------------------------- #
# Prebuilt messages for scanner pipeline                                       #
# --------------------------------------------------------------------------- #

def notify_scan_complete(num_results, num_domestic, num_international):
    """Notify that a scan completed."""
    notify(
        f"Scan complete: {num_results} results "
        f"({num_domestic} domestic, {num_international} international)",
        subject="FareDrop scan complete",
    )


def notify_newsletter_ready(subject, num_deals, num_domestic, num_international, draft_url=None):
    """Notify that a newsletter draft is ready for review."""
    lines = [
        f"Newsletter draft ready for review:",
        f"  Subject: {subject}",
        f"  Deals: {num_deals} ({num_domestic} domestic, {num_international} intl)",
    ]
    if draft_url:
        lines.append(f"  Review: {draft_url}")

    notify("\n".join(lines), subject="FareDrop newsletter ready")


def notify_no_deals():
    """Notify that a scan found too few deals for a newsletter."""
    notify(
        "Scan completed but too few deals found for a newsletter. "
        "Will try again next run.",
        subject="FareDrop: no newsletter this run",
    )


def notify_error(error_message):
    """Notify about a pipeline error."""
    notify(
        f"Pipeline error: {error_message}",
        subject="FareDrop ERROR",
    )
