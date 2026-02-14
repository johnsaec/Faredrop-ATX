"""
Deal scoring algorithm with separate domestic/international thresholds.

International flights are inherently more expensive, so scoring uses more lenient
percentage thresholds and adds absolute dollar savings as a factor.
"""

import logging

logger = logging.getLogger(__name__)

# --------------------------------------------------------------------------- #
# Route classification                                                         #
# --------------------------------------------------------------------------- #

DOMESTIC_DESTINATIONS = {
    "LAX", "SFO", "JFK", "EWR", "MIA", "ORD", "SEA", "DEN", "BOS",
    "DCA", "LAS", "MSY", "ATL", "PHX", "SJU", "HNL",
}

INTERNATIONAL_DESTINATIONS = {
    # Mexico/Caribbean
    "CUN", "SJD", "PVR", "MBJ",
    # Europe
    "LHR", "CDG", "BCN", "FCO", "AMS", "LIS",
    # Other international
    "NRT", "BOG", "LIR", "PTY",
}

ULCC_CARRIERS = {"Spirit", "Frontier", "Allegiant", "Sun Country"}
MAJOR_CARRIERS = {"Delta", "United", "American", "Southwest", "JetBlue", "Alaska"}


def is_international(destination_code):
    if destination_code in INTERNATIONAL_DESTINATIONS:
        return True
    if destination_code in DOMESTIC_DESTINATIONS:
        return False
    # Default: treat unknown as international if not in domestic set
    return destination_code not in DOMESTIC_DESTINATIONS


# --------------------------------------------------------------------------- #
# Primary scoring                                                              #
# --------------------------------------------------------------------------- #

def score_deal(price_insights, flight_info, destination_code):
    """Score a deal from 0-100. Uses different thresholds for domestic vs international.

    Args:
        price_insights: dict from Google Flights API with lowest_price, price_level,
                        typical_price_range.
        flight_info: dict with nonstop, airline, num_stops, total_duration.
        destination_code: IATA airport code for the destination.

    Returns:
        int score 0-100, or 0 if deal should be skipped.
    """
    if not price_insights:
        return 0

    lowest = price_insights.get("lowest_price")
    level = price_insights.get("price_level")
    typical_range = price_insights.get("typical_price_range", [0, 0])
    typical_low = typical_range[0] if len(typical_range) > 0 else 0
    typical_high = typical_range[1] if len(typical_range) > 1 else 0

    if not lowest or level == "high":
        return 0

    intl = is_international(destination_code)

    # Base score from Google's price level assessment
    score = _base_score(level, intl)

    # Savings bonus (percentage-based, with different thresholds)
    score += _savings_bonus(lowest, typical_low, intl)

    # Absolute dollar savings bonus (matters more for international)
    if intl:
        score += _absolute_savings_bonus(lowest, typical_low)

    # Secondary adjustments from flight details
    if flight_info:
        score += _flight_adjustments(flight_info, intl)

    return max(0, min(100, score))


def _base_score(level, international):
    """Base score from Google's price_level classification."""
    if level == "low":
        return 60 if international else 65
    elif level == "typical":
        # International "typical" gets a higher base -- a typical-priced Europe
        # fare can still be newsletter-worthy if absolute savings are large
        return 40 if international else 30
    return 0


def _savings_bonus(lowest, typical_low, international):
    """Bonus points based on percentage below typical price."""
    if typical_low <= 0:
        return 0

    pct_below = ((typical_low - lowest) / typical_low) * 100

    if international:
        # More lenient thresholds for international
        # $200 off a $900 Europe fare = 22% -- that's a great deal
        if pct_below >= 35:
            return 30
        elif pct_below >= 20:
            return 20
        elif pct_below >= 10:
            return 10
        return 0
    else:
        # Domestic: higher percentage thresholds since fares are lower
        if pct_below >= 50:
            return 30
        elif pct_below >= 30:
            return 20
        elif pct_below >= 15:
            return 10
        return 0


def _absolute_savings_bonus(lowest, typical_low):
    """Bonus for large absolute dollar savings (international only)."""
    if typical_low <= 0:
        return 0

    dollar_savings = typical_low - lowest

    if dollar_savings >= 300:
        return 15
    elif dollar_savings >= 200:
        return 10
    elif dollar_savings >= 100:
        return 5
    return 0


def _flight_adjustments(flight_info, international):
    """Secondary scoring adjustments based on flight characteristics."""
    adj = 0
    nonstop = flight_info.get("nonstop", False)
    airline = flight_info.get("airline", "")
    num_stops = flight_info.get("num_stops", 0)
    duration = flight_info.get("total_duration", 0)

    # Nonstop bonus
    if nonstop:
        adj += 10

    # Carrier quality
    if airline in MAJOR_CARRIERS:
        adj += 5
    elif airline in ULCC_CARRIERS:
        adj -= 10

    # Stop penalties
    if num_stops > 1:
        adj -= 15

    # Duration penalties (different thresholds for domestic vs international)
    if international:
        if duration > 1200:  # >20 hours is excessive even for international
            adj -= 15
    else:
        if duration > 720:  # >12 hours for domestic is bad
            adj -= 20
        elif duration <= 300:  # Under 5 hours domestic is nice
            adj += 5

    return adj


# --------------------------------------------------------------------------- #
# Deal selection                                                               #
# --------------------------------------------------------------------------- #

# Thresholds
DOMESTIC_GREAT_THRESHOLD = 75
DOMESTIC_GOOD_THRESHOLD = 60
INTERNATIONAL_GREAT_THRESHOLD = 65
INTERNATIONAL_GOOD_THRESHOLD = 50

MAX_DOMESTIC_DEALS = 4
MAX_INTERNATIONAL_DEALS = 3


def select_deals(scored_deals):
    """Select deals for the newsletter, split into domestic and international.

    Args:
        scored_deals: list of dicts, each with 'deal_score', 'destination', and fare data.

    Returns:
        dict with 'domestic' and 'international' lists of deals, sorted by score desc.
    """
    domestic = []
    international = []

    for deal in scored_deals:
        code = deal.get("destination", "")
        score = deal.get("deal_score", 0)

        if is_international(code):
            if score >= INTERNATIONAL_GOOD_THRESHOLD:
                international.append(deal)
        else:
            if score >= DOMESTIC_GOOD_THRESHOLD:
                domestic.append(deal)

    # Sort by score descending
    domestic.sort(key=lambda d: d["deal_score"], reverse=True)
    international.sort(key=lambda d: d["deal_score"], reverse=True)

    # Cap per category
    domestic = domestic[:MAX_DOMESTIC_DEALS]
    international = international[:MAX_INTERNATIONAL_DEALS]

    # If we have very few deals total, lower thresholds
    total = len(domestic) + len(international)
    if total < 3:
        # Re-select with lowered thresholds
        domestic = [d for d in scored_deals
                    if not is_international(d.get("destination", ""))
                    and d.get("deal_score", 0) >= DOMESTIC_GOOD_THRESHOLD - 15]
        international = [d for d in scored_deals
                         if is_international(d.get("destination", ""))
                         and d.get("deal_score", 0) >= INTERNATIONAL_GOOD_THRESHOLD - 15]
        domestic.sort(key=lambda d: d["deal_score"], reverse=True)
        international.sort(key=lambda d: d["deal_score"], reverse=True)
        domestic = domestic[:MAX_DOMESTIC_DEALS]
        international = international[:MAX_INTERNATIONAL_DEALS]

    logger.info(f"Selected {len(domestic)} domestic + {len(international)} international deals")
    return {"domestic": domestic, "international": international}


# --------------------------------------------------------------------------- #
# Helpers                                                                      #
# --------------------------------------------------------------------------- #

def compute_savings_pct(lowest_price, typical_low):
    """Compute percentage savings vs typical low price."""
    if not typical_low or typical_low <= 0:
        return 0
    return round(((typical_low - lowest_price) / typical_low) * 100)
