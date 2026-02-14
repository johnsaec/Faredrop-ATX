"""
Fare scanner using SerpApi's Google Travel Explore + Google Flights engines.

Two-phase approach:
  1. Explore sweep - bulk discovery of cheap destinations from AUS (few API calls)
  2. Detail lookup - targeted Google Flights calls for promising routes to get price_insights
"""

import os
import time
import logging
from datetime import datetime, timedelta
from serpapi import GoogleSearch
from dotenv import load_dotenv

load_dotenv()

logger = logging.getLogger(__name__)

SERPAPI_KEY = os.getenv("SERPAPI_KEY")

# Delay between API calls to stay under rate limits
API_DELAY_SECONDS = 1.5

# --------------------------------------------------------------------------- #
# Route config                                                                 #
# --------------------------------------------------------------------------- #

DESTINATIONS = {
    # Beach/Resort
    "CUN": "Cancun",
    "SJD": "Los Cabos",
    "PVR": "Puerto Vallarta",
    "MBJ": "Montego Bay",
    "HNL": "Honolulu",
    "SJU": "San Juan",
    # Major US Cities
    "LAX": "Los Angeles",
    "SFO": "San Francisco",
    "JFK": "New York JFK",
    "EWR": "Newark",
    "MIA": "Miami",
    "ORD": "Chicago",
    "SEA": "Seattle",
    "DEN": "Denver",
    "BOS": "Boston",
    "DCA": "Washington DC",
    "LAS": "Las Vegas",
    "MSY": "New Orleans",
    "ATL": "Atlanta",
    "PHX": "Phoenix",
    # Europe
    "LHR": "London",
    "CDG": "Paris",
    "BCN": "Barcelona",
    "FCO": "Rome",
    "AMS": "Amsterdam",
    "LIS": "Lisbon",
    # International Other
    "NRT": "Tokyo",
    "BOG": "Bogota",
    "LIR": "Liberia (Costa Rica)",
    "PTY": "Panama City",
}


# --------------------------------------------------------------------------- #
# Date generation                                                              #
# --------------------------------------------------------------------------- #

def generate_date_pairs(months_out_start=2, months_out_end=9):
    """Generate scanning date pairs for long weekends (Thu-Mon) and week trips (Sat-Sat).

    Returns list of dicts with outbound_date, return_date, trip_type.
    Generates one pair every ~2 weeks for each trip type.
    """
    today = datetime.now()
    start = today + timedelta(days=months_out_start * 30)
    end = today + timedelta(days=months_out_end * 30)

    pairs = []

    # Long weekends: Thursday -> Monday (4 nights), every 2 weeks
    cursor = start
    # Advance to next Thursday
    days_to_thu = (3 - cursor.weekday()) % 7
    if days_to_thu == 0 and cursor <= today:
        days_to_thu = 7
    cursor += timedelta(days=days_to_thu)

    while cursor < end:
        outbound = cursor.strftime("%Y-%m-%d")
        return_date = (cursor + timedelta(days=4)).strftime("%Y-%m-%d")
        pairs.append({
            "outbound_date": outbound,
            "return_date": return_date,
            "trip_type": "long_weekend",
        })
        cursor += timedelta(weeks=2)

    # Week trips: Saturday -> Saturday (7 nights), every 2 weeks
    cursor = start
    days_to_sat = (5 - cursor.weekday()) % 7
    if days_to_sat == 0 and cursor <= today:
        days_to_sat = 7
    cursor += timedelta(days=days_to_sat)

    while cursor < end:
        outbound = cursor.strftime("%Y-%m-%d")
        return_date = (cursor + timedelta(days=7)).strftime("%Y-%m-%d")
        pairs.append({
            "outbound_date": outbound,
            "return_date": return_date,
            "trip_type": "week",
        })
        cursor += timedelta(weeks=2)

    return pairs


# --------------------------------------------------------------------------- #
# Phase 1: Explore sweep                                                       #
# --------------------------------------------------------------------------- #

def scan_explore(departure_id="AUS", trip_duration=None, travel_month=0):
    """Use Google Travel Explore API to discover cheap destinations in bulk.

    Args:
        departure_id: Origin airport code.
        trip_duration: 1=weekend, 2=1 week (default), 3=2 weeks. None for API default.
        travel_month: 1-12 for specific month, 0 for all months (next 6 months).

    Returns:
        List of destination dicts with keys:
            destination_code, destination_name, country, flight_price,
            start_date, end_date, flight_duration, num_stops, airline
    """
    params = {
        "engine": "google_travel_explore",
        "departure_id": departure_id,
        "hl": "en",
        "gl": "us",
        "currency": "USD",
        "travel_month": travel_month,
        "api_key": SERPAPI_KEY,
    }
    if trip_duration is not None:
        params["trip_duration"] = trip_duration

    logger.info(f"Explore sweep: {departure_id}, month={travel_month}, duration={trip_duration}")
    search = GoogleSearch(params)
    results = search.get_dict()

    if "error" in results:
        logger.error(f"Explore API error: {results['error']}")
        return []

    destinations_raw = results.get("destinations", [])
    destinations = []

    for dest in destinations_raw:
        airport_info = dest.get("destination_airport", {})
        code = airport_info.get("code", "") or airport_info.get("id", "")

        destinations.append({
            "destination_code": code,
            "destination_name": dest.get("name", ""),
            "country": dest.get("country", ""),
            "flight_price": dest.get("flight_price"),
            "start_date": dest.get("start_date"),
            "end_date": dest.get("end_date"),
            "flight_duration": dest.get("flight_duration"),
            "num_stops": dest.get("number_of_stops"),
            "airline": dest.get("airline"),
            "airline_code": dest.get("airline_code"),
        })

    logger.info(f"Explore returned {len(destinations)} destinations")
    return destinations


def run_explore_sweep(departure_id="AUS"):
    """Run multiple Explore calls to cover weekends and week trips across upcoming months.

    Returns deduplicated list of destinations with lowest price seen per route.
    """
    all_destinations = []

    # Weekend trips (duration=1) and week trips (duration=2), across months
    for duration in [1, 2]:
        # travel_month=0 means "flexible across next 6 months"
        dests = scan_explore(departure_id, trip_duration=duration, travel_month=0)
        all_destinations.extend(dests)
        time.sleep(API_DELAY_SECONDS)

    # Deduplicate: keep cheapest price per destination code
    best_by_dest = {}
    for dest in all_destinations:
        code = dest["destination_code"]
        price = dest.get("flight_price")
        if not code or price is None:
            continue
        if code not in best_by_dest or price < best_by_dest[code]["flight_price"]:
            best_by_dest[code] = dest

    deduplicated = list(best_by_dest.values())
    logger.info(f"Explore sweep found {len(deduplicated)} unique destinations")
    return deduplicated


# --------------------------------------------------------------------------- #
# Phase 2: Detail lookup via Google Flights                                    #
# --------------------------------------------------------------------------- #

def get_flight_details(departure_id, arrival_id, outbound_date, return_date):
    """Get detailed flight info + price_insights for a specific route and dates.

    Returns dict with:
        origin, destination, destination_name, outbound_date, return_date,
        price_insights, best_flights, other_flights, google_flights_url
    """
    params = {
        "engine": "google_flights",
        "departure_id": departure_id,
        "arrival_id": arrival_id,
        "outbound_date": outbound_date,
        "return_date": return_date,
        "currency": "USD",
        "hl": "en",
        "gl": "us",
        "type": "1",  # Round trip
        "api_key": SERPAPI_KEY,
    }

    logger.info(f"Flight details: {departure_id}->{arrival_id} {outbound_date} to {return_date}")
    search = GoogleSearch(params)
    results = search.get_dict()

    if "error" in results:
        logger.error(f"Flights API error for {arrival_id}: {results['error']}")
        return None

    price_insights = results.get("price_insights")
    best_flights = results.get("best_flights", [])
    other_flights = results.get("other_flights", [])
    google_flights_url = results.get("search_metadata", {}).get("google_flights_url", "")

    # Extract best option from best_flights
    best_option = _extract_best_option(best_flights)

    return {
        "origin": departure_id,
        "destination": arrival_id,
        "destination_name": DESTINATIONS.get(arrival_id, arrival_id),
        "outbound_date": outbound_date,
        "return_date": return_date,
        "price_insights": price_insights,
        "best_option": best_option,
        "all_best_flights": best_flights,
        "all_other_flights": other_flights,
        "google_flights_url": google_flights_url,
    }


def _extract_best_option(best_flights):
    """Extract key info from the top best_flights entry."""
    if not best_flights:
        return None

    flight = best_flights[0]
    legs = flight.get("flights", [])
    num_stops = len(legs) - 1
    airline = legs[0].get("airline", "Unknown") if legs else "Unknown"

    return {
        "price": flight.get("price"),
        "total_duration": flight.get("total_duration"),
        "num_stops": num_stops,
        "airline": airline,
        "nonstop": num_stops == 0,
    }


# --------------------------------------------------------------------------- #
# Scanning strategies                                                          #
# --------------------------------------------------------------------------- #

def scan_routes_with_explore(departure_id="AUS", price_ceiling=None):
    """Strategy 1: Use Explore to discover cheap destinations, then get details.

    Efficient — uses ~2 Explore calls + N detail calls for promising routes.

    Args:
        departure_id: Origin airport.
        price_ceiling: Only fetch details for Explore prices below this. None = no filter.

    Returns:
        List of detail dicts (from get_flight_details) for promising routes.
    """
    explore_results = run_explore_sweep(departure_id)

    # Filter to destinations in our route list, or below price ceiling
    promising = []
    for dest in explore_results:
        code = dest["destination_code"]
        price = dest.get("flight_price")

        # Must be in our tracked routes
        if code not in DESTINATIONS:
            continue

        # Apply price ceiling if set
        if price_ceiling and price and price > price_ceiling:
            continue

        promising.append(dest)

    logger.info(f"Fetching details for {len(promising)} promising routes")

    detailed = []
    for dest in promising:
        start = dest.get("start_date")
        end = dest.get("end_date")
        if not start or not end:
            continue

        detail = get_flight_details(departure_id, dest["destination_code"], start, end)
        if detail and detail.get("price_insights"):
            detailed.append(detail)

        time.sleep(API_DELAY_SECONDS)

    return detailed


def scan_routes_direct(departure_id="AUS", routes=None, max_date_pairs=4):
    """Strategy 2: Direct Google Flights calls for specific routes and dates.

    Fallback if Explore doesn't return enough data. More API calls but guaranteed coverage.

    Args:
        departure_id: Origin airport.
        routes: List of destination codes. Defaults to all DESTINATIONS.
        max_date_pairs: Max date pairs to scan per route (limits API usage).

    Returns:
        List of detail dicts (from get_flight_details).
    """
    if routes is None:
        routes = list(DESTINATIONS.keys())

    date_pairs = generate_date_pairs()
    # Limit date pairs to control API usage
    date_pairs = date_pairs[:max_date_pairs]

    logger.info(f"Direct scan: {len(routes)} routes x {len(date_pairs)} dates = {len(routes) * len(date_pairs)} calls")

    detailed = []
    for dest_code in routes:
        for dp in date_pairs:
            detail = get_flight_details(
                departure_id,
                dest_code,
                dp["outbound_date"],
                dp["return_date"],
            )
            if detail and detail.get("price_insights"):
                detail["trip_type"] = dp["trip_type"]
                detailed.append(detail)

            time.sleep(API_DELAY_SECONDS)

    return detailed


def run_scan(departure_id="AUS"):
    """Main scanning entry point. Uses Explore first, falls back to direct for gaps.

    Returns list of detail dicts with price_insights for all scanned routes.
    """
    logger.info(f"Starting scan for {departure_id}")

    # Phase 1: Explore sweep + detail lookups for discovered routes
    results = scan_routes_with_explore(departure_id)
    covered_destinations = {r["destination"] for r in results}

    logger.info(f"Explore covered {len(covered_destinations)} destinations with price_insights")

    # Phase 2: Direct scan for any routes Explore missed
    missing = [code for code in DESTINATIONS if code not in covered_destinations]
    if missing:
        logger.info(f"Direct scanning {len(missing)} missing routes: {missing}")
        # Use fewer date pairs for fallback to save API credits
        direct_results = scan_routes_direct(departure_id, routes=missing, max_date_pairs=2)
        results.extend(direct_results)

    logger.info(f"Scan complete: {len(results)} total results with price_insights")
    return results


# --------------------------------------------------------------------------- #
# CLI for testing                                                              #
# --------------------------------------------------------------------------- #

if __name__ == "__main__":
    import json

    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")

    if not SERPAPI_KEY:
        print("ERROR: SERPAPI_KEY not set in .env")
        raise SystemExit(1)

    print("Running Explore sweep for AUS...")
    explore_results = run_explore_sweep("AUS")

    print(f"\nFound {len(explore_results)} destinations:\n")
    for dest in sorted(explore_results, key=lambda d: d.get("flight_price") or 9999):
        price = dest.get("flight_price", "N/A")
        name = dest.get("destination_name", dest["destination_code"])
        tracked = " [TRACKED]" if dest["destination_code"] in DESTINATIONS else ""
        print(f"  ${price:>6}  {dest['destination_code']}  {name}{tracked}")

    # Detail lookup for the cheapest tracked destination
    tracked = [d for d in explore_results if d["destination_code"] in DESTINATIONS]
    if tracked:
        cheapest = min(tracked, key=lambda d: d.get("flight_price") or 9999)
        code = cheapest["destination_code"]
        start = cheapest.get("start_date")
        end = cheapest.get("end_date")

        if start and end:
            print(f"\nFetching flight details for cheapest tracked route: AUS -> {code}...")
            detail = get_flight_details("AUS", code, start, end)

            if detail and detail.get("price_insights"):
                pi = detail["price_insights"]
                print(f"\n  Price level: {pi.get('price_level')}")
                print(f"  Lowest price: ${pi.get('lowest_price')}")
                print(f"  Typical range: ${pi.get('typical_price_range', [0,0])[0]}-${pi.get('typical_price_range', [0,0])[1]}")

                if detail.get("best_option"):
                    bo = detail["best_option"]
                    stops = bo["num_stops"]
                    stop_str = "nonstop" if bo["nonstop"] else f"{stops} stop(s)"
                    print(f"  Best flight: ${bo['price']} on {bo['airline']}, {stop_str}")

            print(f"\nFull detail response saved to scripts/test_explore_detail.json")
            with open("scripts/test_explore_detail.json", "w") as f:
                json.dump(detail, f, indent=2, default=str)
