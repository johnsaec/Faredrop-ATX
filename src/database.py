"""
Supabase database client for storing fare scans, deals, and newsletters.
"""

import os
import logging
from datetime import datetime, timedelta

from dotenv import load_dotenv
from supabase import create_client

from src.deal_scorer import is_international, compute_savings_pct

load_dotenv()

logger = logging.getLogger(__name__)

SUPABASE_URL = os.getenv("SUPABASE_URL")
SUPABASE_KEY = os.getenv("SUPABASE_KEY")

_client = None


def get_client():
    """Lazy-init Supabase client."""
    global _client
    if _client is None:
        if not SUPABASE_URL or not SUPABASE_KEY:
            raise RuntimeError("SUPABASE_URL and SUPABASE_KEY must be set in .env")
        _client = create_client(SUPABASE_URL, SUPABASE_KEY)
    return _client


# --------------------------------------------------------------------------- #
# Fare scans                                                                   #
# --------------------------------------------------------------------------- #

def store_fare_scan(detail):
    """Store a single fare scan result from get_flight_details().

    Args:
        detail: dict from fare_scanner.get_flight_details().

    Returns:
        Inserted row data dict, or None on error.
    """
    pi = detail.get("price_insights") or {}
    bo = detail.get("best_option") or {}
    typical_range = pi.get("typical_price_range", [0, 0])
    dest = detail.get("destination", "")

    row = {
        "origin": detail.get("origin", "AUS"),
        "destination": dest,
        "destination_name": detail.get("destination_name", ""),
        "outbound_date": detail.get("outbound_date"),
        "return_date": detail.get("return_date"),
        "trip_type": detail.get("trip_type", ""),
        "is_international": is_international(dest),
        "lowest_price": pi.get("lowest_price"),
        "price_level": pi.get("price_level"),
        "typical_price_low": typical_range[0] if len(typical_range) > 0 else None,
        "typical_price_high": typical_range[1] if len(typical_range) > 1 else None,
        "nonstop_available": bo.get("nonstop"),
        "best_airline": bo.get("airline"),
        "flight_duration_minutes": bo.get("total_duration"),
        "num_stops": bo.get("num_stops"),
    }

    try:
        result = get_client().table("fare_scans").insert(row).execute()
        return result.data[0] if result.data else None
    except Exception as e:
        logger.error(f"Failed to store fare scan for {dest}: {e}")
        return None


def store_fare_scans(details):
    """Store multiple fare scan results. Returns list of inserted rows."""
    rows = []
    for detail in details:
        row = store_fare_scan(detail)
        if row:
            rows.append(row)
    logger.info(f"Stored {len(rows)}/{len(details)} fare scans")
    return rows


# --------------------------------------------------------------------------- #
# Deals                                                                        #
# --------------------------------------------------------------------------- #

def store_deal(deal, fare_scan_id=None):
    """Store a scored deal.

    Args:
        deal: dict with deal_score, destination, price_insights, best_option, google_flights_url.
        fare_scan_id: UUID of the associated fare_scan row (optional).

    Returns:
        Inserted row data dict, or None on error.
    """
    pi = deal.get("price_insights") or {}
    typical_range = pi.get("typical_price_range", [0, 0])
    typical_low = typical_range[0] if len(typical_range) > 0 else 0
    lowest = pi.get("lowest_price", 0)
    dest = deal.get("destination", "")
    dest_name = deal.get("destination_name", dest)

    row = {
        "fare_scan_id": fare_scan_id,
        "deal_score": deal.get("deal_score", 0),
        "is_international": is_international(dest),
        "savings_pct": compute_savings_pct(lowest, typical_low),
        "headline": f"Austin -> {dest_name}: ${lowest} RT",
        "description": f"{pi.get('price_level', '')} price, typically ${typical_low}-${typical_range[1] if len(typical_range) > 1 else 0}",
        "google_flights_url": deal.get("google_flights_url", ""),
    }

    try:
        result = get_client().table("deals").insert(row).execute()
        return result.data[0] if result.data else None
    except Exception as e:
        logger.error(f"Failed to store deal for {dest}: {e}")
        return None


def store_deals(scored_deals, fare_scan_map=None):
    """Store multiple scored deals.

    Args:
        scored_deals: list of deal dicts with deal_score.
        fare_scan_map: optional dict mapping destination code to fare_scan row id.

    Returns:
        List of inserted row dicts.
    """
    fare_scan_map = fare_scan_map or {}
    rows = []
    for deal in scored_deals:
        dest = deal.get("destination", "")
        scan_id = fare_scan_map.get(dest)
        row = store_deal(deal, fare_scan_id=scan_id)
        if row:
            rows.append(row)
    logger.info(f"Stored {len(rows)}/{len(scored_deals)} deals")
    return rows


def mark_deals_in_newsletter(deal_ids, newsletter_id):
    """Mark deals as included in a specific newsletter."""
    try:
        get_client().table("deals").update({
            "included_in_newsletter": True,
            "newsletter_id": newsletter_id,
        }).in_("id", deal_ids).execute()
        logger.info(f"Marked {len(deal_ids)} deals for newsletter {newsletter_id}")
    except Exception as e:
        logger.error(f"Failed to mark deals in newsletter: {e}")


# --------------------------------------------------------------------------- #
# Newsletters                                                                  #
# --------------------------------------------------------------------------- #

def store_newsletter(newsletter, beehiiv_draft_id=None, num_domestic=0, num_international=0):
    """Store a newsletter draft.

    Args:
        newsletter: dict with subject, body_html, body_text, num_deals.
        beehiiv_draft_id: ID from Beehiiv API after pushing draft.
        num_domestic: count of domestic deals.
        num_international: count of international deals.

    Returns:
        Inserted row data dict, or None on error.
    """
    row = {
        "subject": newsletter.get("subject", ""),
        "body_html": newsletter.get("body_html", ""),
        "body_text": newsletter.get("body_text", ""),
        "beehiiv_draft_id": beehiiv_draft_id,
        "status": "draft",
        "num_deals": newsletter.get("num_deals", 0),
        "num_domestic": num_domestic,
        "num_international": num_international,
    }

    try:
        result = get_client().table("newsletters").insert(row).execute()
        logger.info(f"Stored newsletter draft: '{newsletter.get('subject')}'")
        return result.data[0] if result.data else None
    except Exception as e:
        logger.error(f"Failed to store newsletter: {e}")
        return None


def update_newsletter_status(newsletter_id, status, sent_at=None):
    """Update newsletter status (draft -> reviewed -> sent)."""
    update = {"status": status}
    if sent_at:
        update["sent_at"] = sent_at
    try:
        get_client().table("newsletters").update(update).eq("id", newsletter_id).execute()
        logger.info(f"Newsletter {newsletter_id} status -> {status}")
    except Exception as e:
        logger.error(f"Failed to update newsletter status: {e}")


# --------------------------------------------------------------------------- #
# Price baselines                                                              #
# --------------------------------------------------------------------------- #

def update_price_baseline(origin, destination, trip_type=""):
    """Recalculate price baseline for a route from stored fare scans.

    Computes 30-day and 90-day rolling averages from fare_scans table.
    """
    client = get_client()
    now = datetime.utcnow()
    thirty_days_ago = (now - timedelta(days=30)).isoformat()
    ninety_days_ago = (now - timedelta(days=90)).isoformat()

    try:
        # Fetch recent scans for this route
        query = client.table("fare_scans").select(
            "lowest_price, scanned_at"
        ).eq("origin", origin).eq("destination", destination)

        if trip_type:
            query = query.eq("trip_type", trip_type)

        result_90d = query.gte("scanned_at", ninety_days_ago).execute()
        scans_90d = result_90d.data or []

        if not scans_90d:
            return None

        prices_90d = [s["lowest_price"] for s in scans_90d if s.get("lowest_price")]
        prices_30d = [
            s["lowest_price"] for s in scans_90d
            if s.get("lowest_price") and s.get("scanned_at", "") >= thirty_days_ago
        ]

        baseline = {
            "origin": origin,
            "destination": destination,
            "trip_type": trip_type,
            "is_international": is_international(destination),
            "avg_price_90d": round(sum(prices_90d) / len(prices_90d), 2) if prices_90d else None,
            "avg_price_30d": round(sum(prices_30d) / len(prices_30d), 2) if prices_30d else None,
            "min_price_30d": min(prices_30d) if prices_30d else None,
            "sample_count": len(prices_90d),
            "updated_at": now.isoformat(),
        }

        # Upsert
        client.table("price_baselines").upsert(
            baseline, on_conflict="origin,destination,trip_type"
        ).execute()

        logger.info(f"Updated baseline {origin}->{destination}: 30d avg=${baseline['avg_price_30d']}, 90d avg=${baseline['avg_price_90d']}")
        return baseline

    except Exception as e:
        logger.error(f"Failed to update baseline for {origin}->{destination}: {e}")
        return None


# --------------------------------------------------------------------------- #
# Queries                                                                      #
# --------------------------------------------------------------------------- #

def get_recent_deals(limit=20, min_score=0):
    """Fetch recent deals, ordered by score descending."""
    try:
        result = get_client().table("deals").select("*").gte(
            "deal_score", min_score
        ).order("created_at", desc=True).limit(limit).execute()
        return result.data or []
    except Exception as e:
        logger.error(f"Failed to fetch recent deals: {e}")
        return []


def get_latest_newsletter():
    """Fetch the most recent newsletter."""
    try:
        result = get_client().table("newsletters").select("*").order(
            "created_at", desc=True
        ).limit(1).execute()
        return result.data[0] if result.data else None
    except Exception as e:
        logger.error(f"Failed to fetch latest newsletter: {e}")
        return None


def get_fare_history(destination, days=90):
    """Get fare scan history for a route over the past N days."""
    since = (datetime.utcnow() - timedelta(days=days)).isoformat()
    try:
        result = get_client().table("fare_scans").select(
            "lowest_price, price_level, outbound_date, scanned_at"
        ).eq("destination", destination).gte(
            "scanned_at", since
        ).order("scanned_at", desc=True).execute()
        return result.data or []
    except Exception as e:
        logger.error(f"Failed to fetch fare history for {destination}: {e}")
        return []
