# Flight Deals Scanner MVP

## Project Overview

Build an automated flight deals scanner and newsletter system for Austin (AUS) that finds below-average fares, scores them, and generates a ready-to-send newsletter draft. The goal is a fully automated pipeline that requires <5 min/day of human review.

This is a paid newsletter product. No free tier. Subscribers pay $7.99/month or $59/year for twice-weekly deal emails from their home airport.

---

## Two-System Architecture

This project has two completely separate systems:

### System 1: Deal-Finding Engine (Claude Code / Python)
Automated pipeline that scans fares, scores deals, generates newsletters, and pushes drafts to Beehiiv via API. This is what you're building in Claude Code.

### System 2: Subscriber Platform (Beehiiv — no custom code needed)
Beehiiv handles EVERYTHING subscriber-facing:
- Landing pages (drag-and-drop builder, mobile-optimized, custom domain)
- Paid subscriptions via Stripe (0% commission from Beehiiv)
- Free trial offers (built-in, configurable duration, optional CC required)
- Email delivery and subscriber management
- Meta/TikTok/GA4 tracking pixels (built-in, paste pixel ID in settings)
- Retargeting support (pixel fires on landing pages for Meta custom audiences)
- Referral program (built-in)
- Newsletter A/B testing (subject lines)
- Automations (welcome sequences, trial expiration reminders, upsells)
- API for creating subscribers, pushing posts, managing automations

**No custom landing pages, no Vercel, no Stripe integration to build.** Beehiiv's new Website Builder (launched mid-2025) is a full drag-and-drop page builder with hero sections, testimonials, pricing blocks, CTAs, animations, custom HTML, and mobile-responsive design out of the box.

---

## Acquisition & Offer Strategy

### Pricing
- **Monthly:** $7.99/month
- **Annual:** $59/year (2 months free)

### Two Offers to Test (manual A/B test)

**Offer A — Hormozi Guarantee (paid immediately):**
"Get the best flight deals from Austin, twice a week. Book a deal within 18 months or get a full refund."
- Subscriber pays $7.99/month or $59/year immediately
- No trial period
- Guarantee copy on landing page and welcome email
- Refunds handled manually via Stripe if anyone claims (expect <5% refund rate)

**Offer B — 60-Day Free Trial (credit card required):**
- Subscriber enters CC, gets 60 days free
- Auto-converts to paid after 60 days
- Beehiiv handles trial setup, expiration reminders, and upgrade flow natively
- Configure in Beehiiv: Monetize > Paid Subscriptions > Paid Tiers > Add New Offer

### How to A/B Test Offers
Beehiiv doesn't support simultaneous landing page split testing. Instead:
1. Build two landing pages in Beehiiv's Website Builder (Page A = Hormozi, Page B = Trial)
2. Run Meta ads to Page A for 2 weeks with set budget and audience
3. Switch to Page B for 2 weeks with same budget and audience
4. Compare: cost per conversion, trial-to-paid rate, refund rate
5. Kill the loser, scale the winner

### Paid Acquisition Channels
- **Meta/Instagram ads:** Aspirational travel creative. "I just booked Austin to Barcelona for $312 round trip." Beach photos, travel lifestyle. Run to Beehiiv landing page.
- **Google Search ads:** High-intent keywords — "cheap flights from Austin", "Austin flight deals". More expensive per click but higher conversion.
- **Retargeting:** Meta Pixel installed on Beehiiv landing page. Build custom audience of visitors who didn't convert. Serve retargeting ads at 50-70% lower CPA than cold traffic.
- **SEO/Blog (long game):** Publish posts on Beehiiv's built-in blog. "Cheapest Destinations from Austin in 2026", "When to Book Flights from AUS". Drives free organic traffic over time.

### Acquisition Math
- **Target blended LTV:** $80-$100 (monthly churn ~10%, annual renewal ~65%)
- **Target LTV:CAC ratio:** 3:1
- **Max CAC:** $25-$33 per paying subscriber
- **Cold Meta ads:** $1.50-$3 CPC → 8-12% landing page conversion → $15-$30 per signup
- **With retargeting blended in:** $20-$40 effective CAC achievable

### Beehiiv Landing Page Setup
Use Beehiiv's Website Builder (Website > Builder):
- Choose template, customize with brand colors/fonts
- Add hero section with strong headline + travel imagery
- Add social proof section (subscriber count, testimonials, deal examples)
- Add pricing section with CTA button
- Add FAQ section addressing common objections
- Install Meta Pixel: Website > Builder > Settings > Pixels > paste Meta Pixel ID
- Install GA4: Same settings panel
- Connect custom domain for professional URL
- Create unique signup flows for each landing page variant

### First 90 Days — Validate Before Spending on Ads
1. Build the scanner pipeline (this CLAUDE.md)
2. Run it for 4-6 weeks, manually curate deals, verify quality
3. Launch with organic audience first: Austin subreddit, Facebook groups, personal network
4. Get 100-200 trial signups organically
5. Measure: open rates, click rates, deal quality, trial-to-paid conversion
6. THEN turn on paid ads with confidence

---

## Deal-Finding Engine — Build Plan

### Architecture

```
Cron (2x daily)
  → Step 1: Google Travel Explore API (SerpApi) — sweep cheap destinations from AUS
  → Step 2: Google Flights API (SerpApi) — get price_insights for interesting routes  
  → Step 3: Deal scoring algorithm — rank by savings vs typical price
  → Step 4: Store in Supabase — fare history, deals, newsletter drafts
  → Step 5: Auto-generate newsletter draft — push to Beehiiv via API
  → Step 6: Send notification — Slack/email alert that draft is ready
```

ALL steps are fully automated. Zero manual steps. Human only reviews the final draft before sending (optional — can be fully automated once trust is established).

### Tech Stack

| Component | Tool | Cost |
|-----------|------|------|
| Fare data | SerpApi (Google Flights + Explore engines) | $50-75/month |
| Database | Supabase (free tier) | $0 |
| Newsletter + Landing Pages + Payments | Beehiiv (Scale plan for paid subs) | $43-69/month |
| Hosting/Cron | Railway, Render, or any VPS with cron | $0-10/month |
| Language | Python 3.11+ | — |
| Notifications | Slack webhook or email | $0 |
| Ad Spend (post-validation) | Meta/Instagram + Google Search | $500-1000/month |

**Total infrastructure (pre-ads): $93-155/month**

---

### Phase 1: SerpApi Integration + Fare Scanning

#### 1A: Set up SerpApi client

- Sign up at serpapi.com, get API key
- Install: `pip install google-search-results`
- Store API key in `.env` file (never commit this)

#### 1B: Build the Explore scanner

Use the `google_travel_explore` engine to find cheap destinations from AUS in a single API call. This is the efficient approach — instead of querying 30 routes × 28 date combos individually (840 calls), the Explore API returns all cheap destinations with flexible dates.

```python
# Example Explore API call
from serpapi import GoogleSearch

params = {
    "engine": "google_travel_explore",
    "departure_id": "AUS",
    "hl": "en",
    "gl": "us",
    "currency": "USD",
    # Explore supports flexible date ranges
}

search = GoogleSearch(params)
results = search.get_dict()
```

Research the exact parameters for the Explore engine. Key things to figure out:
- How to set flexible date windows (e.g., "next 2-9 months")
- How to filter by trip duration (weekend vs week)
- What data comes back (destinations, prices, dates)
- How many API credits this consumes vs regular Google Flights

If Explore API doesn't give enough detail, fall back to targeted Google Flights calls for a curated list of 30 popular routes from AUS.

#### 1C: Build the detail scanner

For destinations flagged by the Explore sweep, make targeted Google Flights API calls to get full `price_insights`:

```python
params = {
    "engine": "google_flights",
    "departure_id": "AUS",
    "arrival_id": "CUN",  # e.g., Cancun
    "outbound_date": "2026-05-01",
    "return_date": "2026-05-05",
    "currency": "USD",
    "hl": "en",
    "gl": "us",
    "type": "1",  # Round trip
}

search = GoogleSearch(params)
results = search.get_dict()

# The gold is in price_insights:
# {
#   "lowest_price": 148,
#   "price_level": "low",          ← Google tells us this is cheap
#   "typical_price_range": [280, 450],  ← And what's normal
#   "price_history": [[timestamp, price], ...]  ← Historical trend
# }
```

#### 1D: Route list

Start with these 30 routes from AUS. Organized by category for newsletter variety:

**Beach/Resort:**
CUN (Cancun), SJD (Los Cabos), PVR (Puerto Vallarta), MBJ (Montego Bay), HNL (Honolulu), SJU (San Juan)

**Major US Cities:**
LAX (Los Angeles), SFO (San Francisco), JFK (New York), EWR (Newark), MIA (Miami), ORD (Chicago), SEA (Seattle), DEN (Denver), BOS (Boston), DCA (Washington DC), LAS (Las Vegas), MSY (New Orleans), ATL (Atlanta), PHX (Phoenix)

**Europe:**
LHR (London), CDG (Paris), BCN (Barcelona), FCO (Rome), AMS (Amsterdam), LIS (Lisbon)

**International Other:**
NRT (Tokyo), BOG (Bogota), LIR (Liberia/Costa Rica), PTY (Panama City)

#### 1E: Date scanning strategy

For each route, scan these travel windows (2-9 months out):
- **Long weekends:** Thu→Mon departures, every 2 weeks
- **Week trips:** Sat→Sat, every 2 weeks
- Total: ~14 date combos per scanning period

If using Explore API, dates are flexible and handled automatically. If using direct Google Flights calls, generate date pairs programmatically.

---

### Phase 2: Deal Scoring Algorithm (Domestic / International Split)

Deals are categorized as **domestic** or **international** and scored with different thresholds. International flights are inherently more expensive, so percentage savings thresholds are more lenient and absolute dollar savings are factored in.

#### 2A: Route classification

- **Domestic:** LAX, SFO, JFK, EWR, MIA, ORD, SEA, DEN, BOS, DCA, LAS, MSY, ATL, PHX, SJU, HNL
- **International:** CUN, SJD, PVR, MBJ, LHR, CDG, BCN, FCO, AMS, LIS, NRT, BOG, LIR, PTY

#### 2B: Primary scoring (from Google's price_insights)

**Base score from `price_level`:**

| price_level | Domestic | International |
|-------------|----------|---------------|
| "low"       | 65       | 60            |
| "typical"   | 30       | 40            |
| "high"      | 0 (skip) | 0 (skip)      |

International "typical" gets a higher base because a typical-priced Europe fare can still be newsletter-worthy if absolute dollar savings are large.

**Percentage savings bonus:**

| Savings % | Domestic bonus | International bonus |
|-----------|----------------|---------------------|
| >= 50%    | +30            | —                   |
| >= 35%    | —              | +30                 |
| >= 30%    | +20            | —                   |
| >= 20%    | —              | +20                 |
| >= 15%    | +10            | —                   |
| >= 10%    | —              | +10                 |

**Absolute dollar savings bonus (international only):**

| Dollar savings | Bonus |
|----------------|-------|
| >= $300        | +15   |
| >= $200        | +10   |
| >= $100        | +5    |

This means $200 off a $900 Europe fare (22%) scores well internationally even though that percentage wouldn't move the needle domestically.

#### 2C: Secondary scoring adjustments

Apply bonuses/penalties on top of the base score:

```
# Nonstop bonus: +10 points
# Known major airline (not ultra-low-cost): +5 points
# Under 5 hours flight time (domestic only): +5 points
# Ultra-low-cost carrier (Spirit, Frontier): -10 points
# More than 1 stop: -15 points
# Total duration > 12 hours (domestic): -20 points
# Total duration > 20 hours (international): -15 points
```

#### 2D: Deal thresholds (per category)

**Domestic:**
- Score >= 75: **Great deal** (send in newsletter)
- Score 60-74: **Good deal** (include if more content needed)
- Score < 60: Skip

**International:**
- Score >= 65: **Great deal** (send in newsletter)
- Score 50-64: **Good deal** (include if more content needed)
- Score < 50: Skip

Aim for up to 4 domestic + 3 international deals per newsletter. If fewer than 3 total deals meet thresholds, lower both thresholds by 15 points and re-select.

---

### Phase 3: Supabase Database

#### 3A: Schema

```sql
-- Fare scans: every data point we collect
CREATE TABLE fare_scans (
    id UUID DEFAULT gen_random_uuid() PRIMARY KEY,
    origin TEXT NOT NULL DEFAULT 'AUS',
    destination TEXT NOT NULL,
    destination_name TEXT,
    outbound_date DATE NOT NULL,
    return_date DATE NOT NULL,
    trip_type TEXT,  -- 'long_weekend' or 'week'
    lowest_price INTEGER,
    price_level TEXT,  -- 'low', 'typical', 'high'
    typical_price_low INTEGER,
    typical_price_high INTEGER,
    nonstop_available BOOLEAN,
    best_airline TEXT,
    flight_duration_minutes INTEGER,
    num_stops INTEGER,
    scanned_at TIMESTAMPTZ DEFAULT NOW()
);

-- Deals: scored deals that passed threshold  
CREATE TABLE deals (
    id UUID DEFAULT gen_random_uuid() PRIMARY KEY,
    fare_scan_id UUID REFERENCES fare_scans(id),
    deal_score INTEGER NOT NULL,
    savings_pct NUMERIC,
    headline TEXT,  -- Auto-generated: "Austin → Cancun: $148 RT"
    description TEXT,  -- Auto-generated detail copy
    google_flights_url TEXT,
    included_in_newsletter BOOLEAN DEFAULT FALSE,
    newsletter_id UUID,
    created_at TIMESTAMPTZ DEFAULT NOW()
);

-- Newsletters: draft + send tracking
CREATE TABLE newsletters (
    id UUID DEFAULT gen_random_uuid() PRIMARY KEY,
    subject TEXT,
    body_html TEXT,
    body_text TEXT,
    beehiiv_draft_id TEXT,
    status TEXT DEFAULT 'draft',  -- 'draft', 'reviewed', 'sent'
    num_deals INTEGER,
    sent_at TIMESTAMPTZ,
    created_at TIMESTAMPTZ DEFAULT NOW()
);

-- Price baselines: rolling averages per route (supplemental to Google's)
CREATE TABLE price_baselines (
    id UUID DEFAULT gen_random_uuid() PRIMARY KEY,
    origin TEXT DEFAULT 'AUS',
    destination TEXT NOT NULL,
    trip_type TEXT,
    avg_price_30d NUMERIC,
    avg_price_90d NUMERIC,
    min_price_30d INTEGER,
    sample_count INTEGER,
    updated_at TIMESTAMPTZ DEFAULT NOW(),
    UNIQUE(origin, destination, trip_type)
);
```

#### 3B: Supabase setup

- Create project at supabase.com (free tier)
- Run the schema SQL above
- Get the project URL and anon key for `.env`
- Install: `pip install supabase`

---

### Phase 4: Newsletter Generation + Beehiiv API

#### 4A: Newsletter template

The newsletter should be clean, scannable, aspirational. Not bargain-bin vibes. Deals are split into two sections: **Domestic Deals** and **International Deals**, each with its own header.

```
Subject line options (rotate):
- "[N] deals from Austin this week"
- "Austin to [Best Destination] for $[Price] + [N-1] more deals"
- "$[Price] to [Destination]? Yeah, we found that."

Body structure:

[Header image/logo]

Here are this week's best flight deals from Austin.
These won't last — if one fits your schedule, book it.

--- DOMESTIC DEALS ---

✈️ Austin → Denver — $78 round trip
   Travel: Mar 20-23 (long weekend)
   Usually: $150-$280 | You save: ~48%
   Nonstop on Frontier, 2h 30m
   [Book on Google Flights →]

✈️ Austin → Chicago — $88 round trip
   Travel: Apr 6-13 (week)
   Usually: $180-$300 | You save: ~51%
   Nonstop on American, 2h 45m
   [Book on Google Flights →]

--- INTERNATIONAL DEALS ---

🏖️ Austin → Cancun — $148 round trip
   Travel: May 1-5 (long weekend)
   Usually: $280-$450 | You save: ~47%
   Nonstop on Delta, 2h 40m
   [Book on Google Flights →]

🌍 Austin → Barcelona — $412 round trip
   Travel: Apr 10-17 (week trip)
   Usually: $650-$900 | You save: ~37%
   1 stop on American, 12h 15m
   [Book on Google Flights →]

---

Pro tip: [Rotating travel tip]

[Footer: manage subscription, referral link]
```

#### 4B: Auto-generate copy

The `generate_newsletter()` function in `src/newsletter.py` accepts a deal selection dict with `domestic` and `international` lists, and produces:
- **subject**: Rotated from 3 templates
- **body_html**: Two-section HTML email (Domestic Deals, International Deals) with inline CSS for email clients
- **body_text**: Plain text fallback with ASCII-safe labels
- **num_deals**: Total count

Each deal block includes: destination emoji, price, travel dates, typical price range, savings %, airline, stops, duration, and a Google Flights booking link.

#### 4C: Beehiiv API integration

Beehiiv API handles: pushing newsletter drafts, creating subscribers, enrolling in automations.

```python
import requests
import os

BEEHIIV_API_KEY = os.getenv("BEEHIIV_API_KEY")
BEEHIIV_PUB_ID = os.getenv("BEEHIIV_PUB_ID")
BEEHIIV_BASE = "https://api.beehiiv.com/v2"

headers = {
    "Authorization": f"Bearer {BEEHIIV_API_KEY}",
    "Content-Type": "application/json",
}

# Push newsletter draft
def create_newsletter_draft(subject, html_content):
    url = f"{BEEHIIV_BASE}/publications/{BEEHIIV_PUB_ID}/posts"
    payload = {
        "title": subject,
        "subtitle": "This week's best flight deals from Austin",
        "status": "draft",  # Don't auto-publish
        "content_html": html_content,
    }
    response = requests.post(url, json=payload, headers=headers)
    return response.json()

# Create subscriber via API (for custom integrations if needed)
def create_subscriber(email, utm_source=None, utm_medium=None, tier=None):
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
    response = requests.post(url, json=payload, headers=headers)
    return response.json()

# Enroll subscriber in automation (e.g., welcome sequence)
def enroll_in_automation(email, automation_id):
    url = f"{BEEHIIV_BASE}/publications/{BEEHIIV_PUB_ID}/automation_journeys"
    payload = {
        "email": email,
        "automation_id": automation_id,
    }
    response = requests.post(url, json=payload, headers=headers)
    return response.json()
```

---

### Phase 5: Orchestration

#### 5A: Main scanner script

```python
# scanner.py — the main pipeline
# Runs on cron: 0 6,18 * * * (6 AM and 6 PM daily)

import asyncio

async def run_scan():
    """Full scan pipeline."""
    
    # Step 1: Explore sweep
    explore_results = await scan_explore_destinations("AUS")
    
    # Step 2: Detail lookups for interesting routes
    detailed_fares = []
    for dest in explore_results:
        if dest["price"] < dest.get("typical_high", float("inf")):
            detail = await get_flight_details("AUS", dest["code"], dest["dates"])
            detailed_fares.append(detail)
    
    # Step 3: Score deals
    scored_deals = []
    for fare in detailed_fares:
        score = score_deal(fare["price_insights"], fare["flight_info"])
        if score >= 60:
            scored_deals.append({**fare, "deal_score": score})
    
    # Step 4: Store in Supabase
    await store_fare_scans(detailed_fares)
    await store_deals(scored_deals)
    
    # Step 5: Generate newsletter if enough deals
    top_deals = sorted(scored_deals, key=lambda x: x["deal_score"], reverse=True)[:5]
    
    if len(top_deals) >= 2:  # Need at least 2 deals for a newsletter
        newsletter = generate_newsletter(top_deals)
        draft_id = await push_to_beehiiv(newsletter)
        await store_newsletter(newsletter, draft_id)
        await send_notification(f"Newsletter draft ready: {len(top_deals)} deals found")
    else:
        await send_notification(f"Only {len(top_deals)} deals found. No newsletter generated.")

if __name__ == "__main__":
    asyncio.run(run_scan())
```

#### 5B: Cron setup

```bash
# On Railway/Render, use their built-in cron scheduling
# On a VPS:
crontab -e
# Add:
0 6,18 * * * cd /path/to/project && python scanner.py >> /var/log/flight-scanner.log 2>&1
```

#### 5C: Notification

```python
# Slack webhook notification
def send_notification(message):
    webhook_url = os.getenv("SLACK_WEBHOOK_URL")
    requests.post(webhook_url, json={"text": message})
```

---

## File Structure

```
flight-deals-scanner/
├── .env                    # API keys (SerpApi, Supabase, Beehiiv, Slack)
├── .env.example            # Template without real keys
├── .gitignore
├── requirements.txt        # Dependencies
├── CLAUDE.md               # This file
├── scanner.py              # Main pipeline orchestrator
├── src/
│   ├── __init__.py
│   ├── fare_scanner.py     # SerpApi integration (Explore + Flights)
│   ├── deal_scorer.py      # Scoring algorithm
│   ├── newsletter.py       # Template + copy generation
│   ├── beehiiv.py          # Beehiiv API client
│   ├── database.py         # Supabase client + queries
│   ├── notifications.py    # Slack/email alerts
│   └── config.py           # Route definitions, thresholds, settings
├── templates/
│   └── newsletter.html     # HTML email template
├── tests/
│   ├── test_scorer.py      # Unit tests for deal scoring
│   ├── test_newsletter.py  # Test newsletter generation
│   └── test_fixtures/      # Sample API responses for testing
└── scripts/
    ├── setup_supabase.sql  # Database schema
    └── test_api.py         # Quick script to test SerpApi connection
```

---

## Environment Variables

```bash
# .env
SERPAPI_KEY=your_serpapi_key_here
SUPABASE_URL=https://your-project.supabase.co
SUPABASE_KEY=your_supabase_anon_key
BEEHIIV_API_KEY=your_beehiiv_api_key
BEEHIIV_PUB_ID=your_publication_id
SLACK_WEBHOOK_URL=https://hooks.slack.com/services/xxx/yyy/zzz
```

---

## Requirements

```
google-search-results>=2.4.2
supabase>=2.0.0
requests>=2.31.0
python-dotenv>=1.0.0
```

---

## Build Order (suggested)

1. **Start here → `scripts/test_api.py`**: Make a single SerpApi call for AUS→CUN and print the response. Verify you get `price_insights` data back. This validates the entire concept in 10 minutes.

2. **`src/fare_scanner.py`**: Build the Explore sweep + detail lookup functions. Test with a few routes.

3. **`src/deal_scorer.py`**: Implement scoring. Test with sample API responses saved as fixtures.

4. **`src/database.py`**: Set up Supabase connection. Run `setup_supabase.sql`. Store some test scans.

5. **`src/newsletter.py`**: Build the template and copy generator. Test with mock deal data.

6. **`src/beehiiv.py`**: Connect to Beehiiv API. Push a test draft.

7. **`scanner.py`**: Wire everything together. Run end-to-end.

8. **Deploy**: Set up cron on Railway/Render/VPS.

9. **Beehiiv setup (manual, not Claude Code)**:
   - Create publication, connect custom domain
   - Build landing page A (Hormozi guarantee) in Website Builder
   - Build landing page B (60-day trial) in Website Builder
   - Configure paid subscription tiers ($7.99/month, $59/year)
   - Configure free trial offer (60 days, CC required)
   - Install Meta Pixel (Website > Builder > Settings > Pixels)
   - Install GA4 pixel
   - Set up welcome automation sequence
   - Set up trial expiration reminder email

---

## Key Decisions Made

- **SerpApi over Amadeus/Skyscanner**: SerpApi gives us Google's `price_insights` which already classifies fares as low/typical/high. This eliminates the need to build our own baseline database. Huge shortcut.
- **Explore API first, Flights API second**: The Explore engine finds cheap destinations in bulk (few API calls). Flights API fills in details only for promising routes. This keeps API costs at $50-75/month instead of $500+.
- **Supabase over raw Postgres**: Free tier is generous, comes with API client, easy to set up. We store fare history to build our own supplemental baselines over time, but don't depend on them for v1.
- **Beehiiv for EVERYTHING subscriber-facing**: Landing pages, payments, email, automations, pixel tracking, referrals. No custom frontend needed. Their new Website Builder (mid-2025) is a full drag-and-drop page builder. Scale plan ($43-69/month) includes paid subscriptions, automations, A/B testing, and 0% commission on subscription revenue.
- **No custom landing pages / No Vercel**: Over-engineering for validation stage. Beehiiv handles landing pages with Meta Pixel for retargeting. Build custom pages later only if conversion optimization demands it (spending $1K+/month on ads).
- **Paid-only model**: No free tier. $7.99/month or $59/year. Two offers to test: Hormozi guarantee vs. 60-day free trial. Validates willingness to pay immediately.
- **Austin-first, multi-city later**: Start with AUS as single origin. The architecture supports adding more origins trivially — just add more departure_id values to the scan config. Multi-city is a config change, not a code change.

---

## What Success Looks Like (MVP)

- Scanner runs 2x daily without errors
- Finds 3-5 legitimate deals per scan (most scans)
- Newsletter draft auto-generated with accurate copy
- Human review takes <5 minutes
- Total pipeline latency: <10 minutes from cron trigger to draft ready
- API cost stays under $75/month
- First newsletter sent within 1 week of starting build
- Landing pages live with pixel tracking within 2 weeks
- First 100 organic signups within 30 days
- Paid ads turned on after product quality validated

---

## Future Enhancements (post-MVP)

- Multi-city support (subscriber selects home airport at signup)
- Beehiiv subscriber segmentation by origin airport
- Affiliate links (travel credit cards $50-200/approval, insurance, luggage, VPN)
- Sponsor slots in newsletter ($30 CPM at scale)
- Custom landing pages on Vercel (only if A/B testing needs exceed Beehiiv's capabilities)
- Referral program via Beehiiv built-in feature
- AI-generated travel content per destination
- AI travel influencer content for Instagram/TikTok ads
- Price alert system (notify subscriber for specific route)
- Full automation (auto-send without human review)
- Mobile app with push notifications
