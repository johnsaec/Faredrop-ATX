"""
Quick test script to verify SerpApi connection and price_insights data.

Makes a single Google Flights API call for AUS → CUN (Cancun) round trip
and prints the response, focusing on price_insights.

Usage:
    python scripts/test_api.py

Requires .env file with:
    SERPAPI_KEY=your_serpapi_key_here
"""

import os
import sys
import json
from datetime import datetime, timedelta
from dotenv import load_dotenv
from serpapi import GoogleSearch

load_dotenv()

SERPAPI_KEY = os.getenv("SERPAPI_KEY")

if not SERPAPI_KEY:
    print("ERROR: SERPAPI_KEY not found in environment.")
    print("Create a .env file with: SERPAPI_KEY=your_key_here")
    sys.exit(1)


def pick_dates():
    """Pick a round trip date pair ~6 weeks out (Thu-Mon long weekend)."""
    today = datetime.now()
    # Find the next Thursday ~6 weeks from now
    target = today + timedelta(weeks=6)
    days_until_thu = (3 - target.weekday()) % 7
    outbound = target + timedelta(days=days_until_thu)
    return_date = outbound + timedelta(days=4)  # Thu → Mon
    return outbound.strftime("%Y-%m-%d"), return_date.strftime("%Y-%m-%d")


def main():
    outbound, return_date = pick_dates()

    print(f"Testing SerpApi Google Flights: AUS -> CUN")
    print(f"Dates: {outbound} -> {return_date}")
    print("-" * 50)

    params = {
        "engine": "google_flights",
        "departure_id": "AUS",
        "arrival_id": "CUN",
        "outbound_date": outbound,
        "return_date": return_date,
        "currency": "USD",
        "hl": "en",
        "gl": "us",
        "type": "1",  # Round trip
        "api_key": SERPAPI_KEY,
    }

    search = GoogleSearch(params)
    results = search.get_dict()

    # Check for errors
    if "error" in results:
        print(f"API ERROR: {results['error']}")
        sys.exit(1)

    # Print price_insights (the key data we need)
    price_insights = results.get("price_insights")
    if price_insights:
        print("\n[OK] price_insights found!\n")
        print(json.dumps(price_insights, indent=2))
    else:
        print("\n[WARN] No price_insights in response.")
        print("Available top-level keys:", list(results.keys()))

    # Print best flight summary if available
    best_flights = results.get("best_flights", [])
    if best_flights:
        print(f"\n--- Best Flights ({len(best_flights)} options) ---")
        for i, flight in enumerate(best_flights, 1):
            price = flight.get("price", "N/A")
            legs = flight.get("flights", [])
            stops = len(legs) - 1
            airline = legs[0].get("airline", "Unknown") if legs else "Unknown"
            duration = flight.get("total_duration", "N/A")
            print(f"  {i}. ${price} — {airline}, {stops} stop(s), {duration} min")

    # Dump full response to file for inspection
    output_path = os.path.join(os.path.dirname(__file__), "test_api_response.json")
    with open(output_path, "w") as f:
        json.dump(results, f, indent=2)
    print(f"\nFull response saved to: {output_path}")


if __name__ == "__main__":
    main()
