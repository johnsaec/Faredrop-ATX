"""
Beehiiv API client for pushing newsletter drafts and managing subscribers.

API docs: https://developers.beehiiv.com/docs/v2
"""

import os
import logging

import requests
from dotenv import load_dotenv

load_dotenv()

logger = logging.getLogger(__name__)

BEEHIIV_API_KEY = os.getenv("BEEHIIV_API_KEY")
BEEHIIV_PUB_ID = os.getenv("BEEHIIV_PUB_ID")
BEEHIIV_BASE = "https://api.beehiiv.com/v2"


def _headers():
    return {
        "Authorization": f"Bearer {BEEHIIV_API_KEY}",
        "Content-Type": "application/json",
    }


def _check_config():
    if not BEEHIIV_API_KEY or not BEEHIIV_PUB_ID:
        raise RuntimeError("BEEHIIV_API_KEY and BEEHIIV_PUB_ID must be set in .env")


# --------------------------------------------------------------------------- #
# Newsletter drafts                                                            #
# --------------------------------------------------------------------------- #

def create_draft(subject, html_content, subtitle=None):
    """Push a newsletter draft to Beehiiv. Does NOT auto-send.

    Args:
        subject: Email subject line.
        html_content: Full HTML body.
        subtitle: Optional preview text / subtitle.

    Returns:
        dict with 'id' (Beehiiv post ID) and 'url' (web URL), or None on error.
    """
    _check_config()

    url = f"{BEEHIIV_BASE}/publications/{BEEHIIV_PUB_ID}/posts"
    payload = {
        "title": subject,
        "subtitle": subtitle or "This week's best flight deals from Austin",
        "status": "draft",
        "content_html": html_content,
    }

    try:
        resp = requests.post(url, json=payload, headers=_headers(), timeout=30)
        resp.raise_for_status()
        data = resp.json().get("data", {})
        draft_id = data.get("id", "")
        web_url = data.get("web_url", "")
        logger.info(f"Beehiiv draft created: {draft_id}")
        return {"id": draft_id, "url": web_url}
    except requests.exceptions.HTTPError as e:
        logger.error(f"Beehiiv API error: {e} — {e.response.text if e.response else ''}")
        return None
    except Exception as e:
        logger.error(f"Beehiiv draft creation failed: {e}")
        return None


def get_draft(post_id):
    """Fetch a draft/post by ID."""
    _check_config()
    url = f"{BEEHIIV_BASE}/publications/{BEEHIIV_PUB_ID}/posts/{post_id}"
    try:
        resp = requests.get(url, headers=_headers(), timeout=30)
        resp.raise_for_status()
        return resp.json().get("data")
    except Exception as e:
        logger.error(f"Failed to fetch draft {post_id}: {e}")
        return None


# --------------------------------------------------------------------------- #
# Subscribers                                                                  #
# --------------------------------------------------------------------------- #

def create_subscriber(email, utm_source=None, utm_medium=None, tier=None):
    """Create a subscriber via API.

    Args:
        email: Subscriber email.
        utm_source: Attribution source.
        utm_medium: Attribution medium.
        tier: Subscription tier (e.g., 'premium').

    Returns:
        Response dict or None on error.
    """
    _check_config()

    url = f"{BEEHIIV_BASE}/publications/{BEEHIIV_PUB_ID}/subscriptions"
    payload = {
        "email": email,
        "double_opt_in": "off",
    }
    if utm_source:
        payload["utm_source"] = utm_source
    if utm_medium:
        payload["utm_medium"] = utm_medium
    if tier:
        payload["tier"] = tier

    try:
        resp = requests.post(url, json=payload, headers=_headers(), timeout=30)
        resp.raise_for_status()
        data = resp.json().get("data", {})
        logger.info(f"Subscriber created: {email}")
        return data
    except requests.exceptions.HTTPError as e:
        logger.error(f"Subscriber creation failed for {email}: {e}")
        return None
    except Exception as e:
        logger.error(f"Subscriber creation failed for {email}: {e}")
        return None


def enroll_in_automation(email, automation_id):
    """Enroll a subscriber in a Beehiiv automation (e.g., welcome sequence).

    Args:
        email: Subscriber email.
        automation_id: Beehiiv automation ID.

    Returns:
        Response dict or None on error.
    """
    _check_config()

    url = f"{BEEHIIV_BASE}/publications/{BEEHIIV_PUB_ID}/automation_journeys"
    payload = {
        "email": email,
        "automation_id": automation_id,
    }

    try:
        resp = requests.post(url, json=payload, headers=_headers(), timeout=30)
        resp.raise_for_status()
        logger.info(f"Enrolled {email} in automation {automation_id}")
        return resp.json().get("data")
    except Exception as e:
        logger.error(f"Automation enrollment failed for {email}: {e}")
        return None


# --------------------------------------------------------------------------- #
# Stats (useful for monitoring)                                                #
# --------------------------------------------------------------------------- #

def get_publication_stats():
    """Fetch basic publication stats (subscriber count, etc.)."""
    _check_config()
    url = f"{BEEHIIV_BASE}/publications/{BEEHIIV_PUB_ID}"
    try:
        resp = requests.get(url, headers=_headers(), timeout=30)
        resp.raise_for_status()
        return resp.json().get("data")
    except Exception as e:
        logger.error(f"Failed to fetch publication stats: {e}")
        return None
