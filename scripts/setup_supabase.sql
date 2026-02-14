-- Flight Deals Scanner - Supabase schema
-- Run this in the Supabase SQL Editor (Dashboard > SQL Editor > New query)

-- Fare scans: every data point we collect
CREATE TABLE fare_scans (
    id UUID DEFAULT gen_random_uuid() PRIMARY KEY,
    origin TEXT NOT NULL DEFAULT 'AUS',
    destination TEXT NOT NULL,
    destination_name TEXT,
    outbound_date DATE NOT NULL,
    return_date DATE NOT NULL,
    trip_type TEXT,  -- 'long_weekend' or 'week'
    is_international BOOLEAN DEFAULT FALSE,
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
    is_international BOOLEAN DEFAULT FALSE,
    savings_pct NUMERIC,
    headline TEXT,
    description TEXT,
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
    num_domestic INTEGER,
    num_international INTEGER,
    sent_at TIMESTAMPTZ,
    created_at TIMESTAMPTZ DEFAULT NOW()
);

-- Price baselines: rolling averages per route (supplemental to Google's)
CREATE TABLE price_baselines (
    id UUID DEFAULT gen_random_uuid() PRIMARY KEY,
    origin TEXT DEFAULT 'AUS',
    destination TEXT NOT NULL,
    trip_type TEXT,
    is_international BOOLEAN DEFAULT FALSE,
    avg_price_30d NUMERIC,
    avg_price_90d NUMERIC,
    min_price_30d INTEGER,
    sample_count INTEGER,
    updated_at TIMESTAMPTZ DEFAULT NOW(),
    UNIQUE(origin, destination, trip_type)
);

-- Indexes for common queries
CREATE INDEX idx_fare_scans_destination ON fare_scans(destination);
CREATE INDEX idx_fare_scans_scanned_at ON fare_scans(scanned_at);
CREATE INDEX idx_deals_score ON deals(deal_score DESC);
CREATE INDEX idx_deals_created ON deals(created_at);
CREATE INDEX idx_newsletters_status ON newsletters(status);
