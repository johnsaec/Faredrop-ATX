"""
Newsletter generation with separate Domestic and International deal sections.

Generates both HTML (for Beehiiv) and plain text versions.
"""

import logging
from datetime import datetime

from src.deal_scorer import is_international, compute_savings_pct

logger = logging.getLogger(__name__)

# --------------------------------------------------------------------------- #
# Destination categorization (for emoji)                                       #
# --------------------------------------------------------------------------- #

DESTINATION_CATEGORIES = {
    # Beach/Resort
    "CUN": "beach", "SJD": "beach", "PVR": "beach", "MBJ": "beach",
    "HNL": "beach", "SJU": "beach", "MIA": "beach",
    # Mountains / Outdoors
    "DEN": "mountain", "PHX": "mountain", "SLC": "mountain",
    # Europe
    "LHR": "europe", "CDG": "europe", "BCN": "europe",
    "FCO": "europe", "AMS": "europe", "LIS": "europe",
    # Tropical
    "LIR": "tropical", "PTY": "tropical", "BOG": "tropical",
    # Asia
    "NRT": "asia",
}

EMOJI_MAP = {
    "beach": "=F0=9F=8F=96=EF=B8=8F",
    "mountain": "=F0=9F=8F=94=EF=B8=8F",
    "europe": "=F0=9F=8C=8D",
    "tropical": "=F0=9F=8C=B4",
    "asia": "=F0=9F=8C=8F",
    "city": "=E2=9C=88=EF=B8=8F",
}

# Use ASCII-safe labels instead of emoji for HTML generation (avoids Windows encoding issues)
SECTION_LABEL_DOMESTIC = "DOMESTIC DEALS"
SECTION_LABEL_INTERNATIONAL = "INTERNATIONAL DEALS"


def _get_emoji_html(destination_code):
    """Get an HTML emoji entity for the destination category."""
    cat = DESTINATION_CATEGORIES.get(destination_code, "city")
    html_map = {
        "beach": "&#127958;",
        "mountain": "&#9968;",
        "europe": "&#127757;",
        "tropical": "&#127796;",
        "asia": "&#127759;",
        "city": "&#9992;&#65039;",
    }
    return html_map.get(cat, "&#9992;&#65039;")


def _get_emoji_text(destination_code):
    """Get a text-safe label for the destination category."""
    cat = DESTINATION_CATEGORIES.get(destination_code, "city")
    text_map = {
        "beach": "[BEACH]",
        "mountain": "[MOUNTAIN]",
        "europe": "[EUROPE]",
        "tropical": "[TROPICAL]",
        "asia": "[ASIA]",
        "city": "[FLIGHT]",
    }
    return text_map.get(cat, "[FLIGHT]")


# --------------------------------------------------------------------------- #
# Date / duration formatting                                                   #
# --------------------------------------------------------------------------- #

def format_dates(outbound, return_date):
    """Format date range for display. e.g., 'May 1-5' or 'Apr 10 - Apr 17'."""
    try:
        out = datetime.strptime(outbound, "%Y-%m-%d")
        ret = datetime.strptime(return_date, "%Y-%m-%d")
    except (ValueError, TypeError):
        return f"{outbound} to {return_date}"

    if out.month == ret.month:
        return f"{out.strftime('%b')} {out.day}-{ret.day}"
    return f"{out.strftime('%b')} {out.day} - {ret.strftime('%b')} {ret.day}"


def format_duration(minutes):
    """Format flight duration. e.g., 145 -> '2h 25m'."""
    if not minutes:
        return "N/A"
    h = minutes // 60
    m = minutes % 60
    return f"{h}h {m}m"


# --------------------------------------------------------------------------- #
# Deal copy generation                                                         #
# --------------------------------------------------------------------------- #

def _build_deal_data(deal):
    """Extract display-ready fields from a scored deal dict."""
    pi = deal.get("price_insights", {})
    bo = deal.get("best_option", {})
    typical_range = pi.get("typical_price_range", [0, 0])
    typical_low = typical_range[0] if len(typical_range) > 0 else 0
    typical_high = typical_range[1] if len(typical_range) > 1 else 0
    lowest = pi.get("lowest_price", 0)
    savings = compute_savings_pct(lowest, typical_low)

    nonstop = bo.get("nonstop", False)
    num_stops = bo.get("num_stops", 0)
    if nonstop:
        stops_str = "Nonstop"
    elif num_stops == 1:
        stops_str = "1 stop"
    else:
        stops_str = f"{num_stops} stops"

    return {
        "destination_code": deal.get("destination", ""),
        "destination_name": deal.get("destination_name", deal.get("destination", "")),
        "lowest_price": lowest,
        "outbound_date": deal.get("outbound_date", ""),
        "return_date": deal.get("return_date", ""),
        "trip_type": deal.get("trip_type", ""),
        "typical_low": typical_low,
        "typical_high": typical_high,
        "savings_pct": savings,
        "stops_str": stops_str,
        "airline": bo.get("airline", ""),
        "duration": bo.get("total_duration", 0),
        "google_flights_url": deal.get("google_flights_url", ""),
        "deal_score": deal.get("deal_score", 0),
    }


# --------------------------------------------------------------------------- #
# Subject line generation                                                      #
# --------------------------------------------------------------------------- #

SUBJECT_TEMPLATES = [
    "{n} deals from Austin this week",
    "Austin to {best_dest} for ${best_price} + {extra} more deals",
    "${best_price} to {best_dest}? Yeah, we found that.",
]


def generate_subject(domestic_deals, international_deals):
    """Generate a subject line from templates."""
    all_deals = domestic_deals + international_deals
    if not all_deals:
        return "This week's flight deals from Austin"

    n = len(all_deals)
    best = min(all_deals, key=lambda d: d["lowest_price"])

    # Rotate based on day-of-year
    idx = datetime.now().timetuple().tm_yday % len(SUBJECT_TEMPLATES)
    template = SUBJECT_TEMPLATES[idx]

    return template.format(
        n=n,
        best_dest=best["destination_name"],
        best_price=best["lowest_price"],
        extra=n - 1,
    )


# --------------------------------------------------------------------------- #
# HTML generation                                                              #
# --------------------------------------------------------------------------- #

def _deal_html(deal_data, index):
    """Generate HTML block for a single deal."""
    emoji = _get_emoji_html(deal_data["destination_code"])
    dates = format_dates(deal_data["outbound_date"], deal_data["return_date"])
    duration = format_duration(deal_data["duration"])
    trip_label = f" ({deal_data['trip_type']})" if deal_data["trip_type"] else ""
    url = deal_data["google_flights_url"]

    return f"""<tr><td style="padding: 16px 0; border-bottom: 1px solid #eee;">
<p style="margin:0 0 4px 0; font-size:18px; font-weight:bold;">
  {emoji} Austin &#8594; {deal_data['destination_name']} &mdash; ${deal_data['lowest_price']} round trip
</p>
<p style="margin:0 0 2px 0; color:#555;">Travel: {dates}{trip_label}</p>
<p style="margin:0 0 2px 0; color:#555;">Usually: ${deal_data['typical_low']}-${deal_data['typical_high']} | You save: ~{deal_data['savings_pct']}%</p>
<p style="margin:0 0 8px 0; color:#555;">{deal_data['stops_str']} on {deal_data['airline']}, {duration}</p>
<a href="{url}" style="color:#1a73e8; text-decoration:none; font-weight:bold;">Book on Google Flights &#8594;</a>
</td></tr>"""


def _section_html(title, deals_data):
    """Generate HTML for a section (domestic or international)."""
    if not deals_data:
        return ""

    rows = "\n".join(_deal_html(d, i) for i, d in enumerate(deals_data))

    return f"""<tr><td style="padding: 24px 0 8px 0;">
<h2 style="margin:0; font-size:16px; text-transform:uppercase; letter-spacing:1px; color:#1a73e8; border-bottom:2px solid #1a73e8; padding-bottom:8px;">{title}</h2>
</td></tr>
<tr><td>
<table width="100%" cellpadding="0" cellspacing="0" role="presentation">
{rows}
</table>
</td></tr>"""


PRO_TIPS = [
    "Set a fare alert on Google Flights for your favorite route. Prices can drop overnight.",
    "Booking on Tuesday or Wednesday often means fewer competing buyers.",
    "Flexible dates? Use Google Flights' date grid to spot the cheapest day to fly.",
    "International deals go fast. If it fits your schedule, book first and plan later.",
    "Credit card travel points can stack with these low fares for even bigger savings.",
    "Most airlines offer free cancellation within 24 hours of booking.",
]


def generate_newsletter_html(domestic_deals, international_deals):
    """Generate full newsletter HTML body.

    Args:
        domestic_deals: list of deal data dicts (from _build_deal_data).
        international_deals: list of deal data dicts.

    Returns:
        HTML string.
    """
    domestic_section = _section_html(SECTION_LABEL_DOMESTIC, domestic_deals)
    intl_section = _section_html(SECTION_LABEL_INTERNATIONAL, international_deals)

    tip_idx = datetime.now().timetuple().tm_yday % len(PRO_TIPS)
    tip = PRO_TIPS[tip_idx]

    return f"""<table width="100%" cellpadding="0" cellspacing="0" role="presentation" style="max-width:600px; margin:0 auto; font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif; color:#222;">
<tr><td style="padding: 24px 16px 0 16px;">
<p style="margin:0 0 4px 0; font-size:15px; color:#555;">Here are this week's best flight deals from Austin.</p>
<p style="margin:0 0 16px 0; font-size:15px; color:#555;">These won't last &mdash; if one fits your schedule, book it.</p>
</td></tr>

<tr><td style="padding: 0 16px;">
<table width="100%" cellpadding="0" cellspacing="0" role="presentation">
{domestic_section}
{intl_section}
</table>
</td></tr>

<tr><td style="padding: 24px 16px; border-top: 1px solid #eee;">
<p style="margin:0; font-size:14px; color:#777;"><strong>Pro tip:</strong> {tip}</p>
</td></tr>
</table>"""


# --------------------------------------------------------------------------- #
# Plain text generation                                                        #
# --------------------------------------------------------------------------- #

def _deal_text(deal_data, index):
    """Generate plain text block for a single deal."""
    label = _get_emoji_text(deal_data["destination_code"])
    dates = format_dates(deal_data["outbound_date"], deal_data["return_date"])
    duration = format_duration(deal_data["duration"])
    trip_label = f" ({deal_data['trip_type']})" if deal_data["trip_type"] else ""

    lines = [
        f"  {label} Austin -> {deal_data['destination_name']} -- ${deal_data['lowest_price']} round trip",
        f"  Travel: {dates}{trip_label}",
        f"  Usually: ${deal_data['typical_low']}-${deal_data['typical_high']} | You save: ~{deal_data['savings_pct']}%",
        f"  {deal_data['stops_str']} on {deal_data['airline']}, {duration}",
        f"  Book: {deal_data['google_flights_url']}",
    ]
    return "\n".join(lines)


def generate_newsletter_text(domestic_deals, international_deals):
    """Generate plain text newsletter body."""
    parts = [
        "Here are this week's best flight deals from Austin.",
        "These won't last -- if one fits your schedule, book it.",
        "",
    ]

    if domestic_deals:
        parts.append("--- DOMESTIC DEALS ---")
        parts.append("")
        for i, d in enumerate(domestic_deals):
            parts.append(_deal_text(d, i))
            parts.append("")

    if international_deals:
        parts.append("--- INTERNATIONAL DEALS ---")
        parts.append("")
        for i, d in enumerate(international_deals):
            parts.append(_deal_text(d, i))
            parts.append("")

    tip_idx = datetime.now().timetuple().tm_yday % len(PRO_TIPS)
    parts.append(f"Pro tip: {PRO_TIPS[tip_idx]}")

    return "\n".join(parts)


# --------------------------------------------------------------------------- #
# Main entry point                                                             #
# --------------------------------------------------------------------------- #

def generate_newsletter(deal_selection):
    """Generate a complete newsletter from selected deals.

    Args:
        deal_selection: dict with 'domestic' and 'international' lists of scored deal dicts.

    Returns:
        dict with 'subject', 'body_html', 'body_text', 'num_deals'.
    """
    domestic_data = [_build_deal_data(d) for d in deal_selection.get("domestic", [])]
    intl_data = [_build_deal_data(d) for d in deal_selection.get("international", [])]

    subject = generate_subject(domestic_data, intl_data)
    html = generate_newsletter_html(domestic_data, intl_data)
    text = generate_newsletter_text(domestic_data, intl_data)

    num_deals = len(domestic_data) + len(intl_data)
    logger.info(f"Generated newsletter: '{subject}' with {num_deals} deals")

    return {
        "subject": subject,
        "body_html": html,
        "body_text": text,
        "num_deals": num_deals,
    }
