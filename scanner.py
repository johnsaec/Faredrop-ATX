"""
scanner.py -- Main pipeline orchestrator.

Runs the full scan -> score -> newsletter -> push cycle.
Designed to run on cron: 0 6,18 * * * (6 AM and 6 PM daily)

Usage:
    python scanner.py              # Full pipeline
    python scanner.py --scan-only  # Scan + score, skip newsletter/push
    python scanner.py --dry-run    # Full pipeline but don't push to Beehiiv or Supabase
"""

import sys
import time
import logging
import argparse
from datetime import datetime

from src.fare_scanner import run_scan
from src.deal_scorer import score_deal, select_deals, is_international
from src.newsletter import generate_newsletter
from src.database import store_fare_scans, store_deals, store_newsletter, mark_deals_in_newsletter
from src.beehiiv import create_draft
from src.notifications import (
    notify_scan_complete,
    notify_newsletter_ready,
    notify_no_deals,
    notify_error,
)

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s [%(name)s] %(message)s",
)
logger = logging.getLogger("scanner")


def run_pipeline(scan_only=False, dry_run=False):
    """Execute the full deal-finding pipeline.

    Args:
        scan_only: If True, scan and score but skip newsletter generation and push.
        dry_run: If True, run everything but don't write to Supabase or Beehiiv.

    Returns:
        dict with pipeline results summary.
    """
    start_time = time.time()
    logger.info("=" * 60)
    logger.info(f"Pipeline started at {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    if dry_run:
        logger.info("DRY RUN -- no writes to Supabase or Beehiiv")
    if scan_only:
        logger.info("SCAN ONLY -- skipping newsletter generation")
    logger.info("=" * 60)

    # ---------------------------------------------------------------------- #
    # Step 1: Scan fares (Explore sweep + detail lookups)                     #
    # ---------------------------------------------------------------------- #
    logger.info("Step 1: Scanning fares...")
    try:
        scan_results = run_scan("AUS")
    except Exception as e:
        logger.error(f"Scan failed: {e}")
        notify_error(f"Scan failed: {e}")
        return {"error": str(e)}

    if not scan_results:
        logger.warning("Scan returned 0 results")
        notify_error("Scan returned 0 results")
        return {"error": "no results"}

    logger.info(f"Step 1 complete: {len(scan_results)} fare results")

    # ---------------------------------------------------------------------- #
    # Step 2: Score deals                                                     #
    # ---------------------------------------------------------------------- #
    logger.info("Step 2: Scoring deals...")
    scored = []
    for result in scan_results:
        pi = result.get("price_insights")
        bo = result.get("best_option")
        dest = result.get("destination", "")

        score = score_deal(pi, bo, dest)
        if score > 0:
            scored.append({**result, "deal_score": score})

    scored.sort(key=lambda d: d["deal_score"], reverse=True)

    num_domestic = sum(1 for d in scored if not is_international(d.get("destination", "")))
    num_international = sum(1 for d in scored if is_international(d.get("destination", "")))

    logger.info(f"Step 2 complete: {len(scored)} scoreable deals ({num_domestic} domestic, {num_international} intl)")

    for d in scored[:10]:
        dest = d.get("destination", "")
        tag = "INTL" if is_international(dest) else "DOM"
        price = d.get("price_insights", {}).get("lowest_price", "?")
        logger.info(f"  [{tag}] {dest} ${price} -- score {d['deal_score']}")

    # ---------------------------------------------------------------------- #
    # Step 3: Store fare scans in Supabase                                    #
    # ---------------------------------------------------------------------- #
    logger.info("Step 3: Storing fare scans...")
    fare_scan_map = {}
    if not dry_run:
        stored_scans = store_fare_scans(scan_results)
        # Build map of destination -> scan ID for linking deals
        for scan_row in stored_scans:
            dest = scan_row.get("destination", "")
            fare_scan_map[dest] = scan_row.get("id")
        logger.info(f"Step 3 complete: {len(stored_scans)} scans stored")
    else:
        logger.info("Step 3 skipped (dry run)")

    # ---------------------------------------------------------------------- #
    # Step 4: Store scored deals in Supabase                                  #
    # ---------------------------------------------------------------------- #
    logger.info("Step 4: Storing deals...")
    if not dry_run:
        stored_deals = store_deals(scored, fare_scan_map=fare_scan_map)
        logger.info(f"Step 4 complete: {len(stored_deals)} deals stored")
    else:
        logger.info("Step 4 skipped (dry run)")

    # Notify scan results
    notify_scan_complete(len(scan_results), num_domestic, num_international)

    if scan_only:
        elapsed = time.time() - start_time
        logger.info(f"Scan-only pipeline done in {elapsed:.1f}s")
        return {
            "scan_results": len(scan_results),
            "scored_deals": len(scored),
            "domestic": num_domestic,
            "international": num_international,
            "elapsed_seconds": round(elapsed, 1),
        }

    # ---------------------------------------------------------------------- #
    # Step 5: Select deals for newsletter                                     #
    # ---------------------------------------------------------------------- #
    logger.info("Step 5: Selecting deals for newsletter...")
    selection = select_deals(scored)
    domestic_deals = selection["domestic"]
    intl_deals = selection["international"]
    total_selected = len(domestic_deals) + len(intl_deals)

    logger.info(f"Step 5 complete: {len(domestic_deals)} domestic + {len(intl_deals)} intl selected")

    if total_selected < 2:
        logger.warning("Not enough deals for a newsletter")
        notify_no_deals()
        elapsed = time.time() - start_time
        return {
            "scan_results": len(scan_results),
            "scored_deals": len(scored),
            "selected_deals": total_selected,
            "newsletter": False,
            "elapsed_seconds": round(elapsed, 1),
        }

    # ---------------------------------------------------------------------- #
    # Step 6: Generate newsletter                                             #
    # ---------------------------------------------------------------------- #
    logger.info("Step 6: Generating newsletter...")
    newsletter = generate_newsletter(selection)
    logger.info(f"Step 6 complete: \"{newsletter['subject']}\" ({newsletter['num_deals']} deals)")

    # ---------------------------------------------------------------------- #
    # Step 7: Push to Beehiiv                                                 #
    # ---------------------------------------------------------------------- #
    draft_id = None
    draft_url = None

    if not dry_run:
        logger.info("Step 7: Pushing draft to Beehiiv...")
        try:
            draft_result = create_draft(newsletter["subject"], newsletter["body_html"])
            if draft_result:
                draft_id = draft_result.get("id")
                draft_url = draft_result.get("url")
                logger.info(f"Step 7 complete: draft {draft_id}")
            else:
                logger.warning("Beehiiv draft creation returned None -- check API key/config")
        except Exception as e:
            logger.error(f"Beehiiv push failed: {e}")
            # Non-fatal: we still store the newsletter locally
    else:
        logger.info("Step 7 skipped (dry run)")

    # ---------------------------------------------------------------------- #
    # Step 8: Store newsletter in Supabase                                    #
    # ---------------------------------------------------------------------- #
    if not dry_run:
        logger.info("Step 8: Storing newsletter in Supabase...")
        store_newsletter(
            newsletter,
            beehiiv_draft_id=draft_id,
            num_domestic=len(domestic_deals),
            num_international=len(intl_deals),
        )
        logger.info("Step 8 complete")
    else:
        logger.info("Step 8 skipped (dry run)")

    # ---------------------------------------------------------------------- #
    # Step 9: Notify                                                          #
    # ---------------------------------------------------------------------- #
    notify_newsletter_ready(
        subject=newsletter["subject"],
        num_deals=total_selected,
        num_domestic=len(domestic_deals),
        num_international=len(intl_deals),
        draft_url=draft_url,
    )

    elapsed = time.time() - start_time
    logger.info("=" * 60)
    logger.info(f"Pipeline complete in {elapsed:.1f}s")
    logger.info("=" * 60)

    # Print plain text preview in dry run mode
    if dry_run:
        print("\n" + "=" * 60)
        print("NEWSLETTER PREVIEW")
        print("=" * 60)
        print(f"Subject: {newsletter['subject']}")
        print("-" * 60)
        print(newsletter["body_text"])
        print("=" * 60)

    return {
        "scan_results": len(scan_results),
        "scored_deals": len(scored),
        "selected_deals": total_selected,
        "domestic": len(domestic_deals),
        "international": len(intl_deals),
        "newsletter": True,
        "subject": newsletter["subject"],
        "beehiiv_draft_id": draft_id,
        "elapsed_seconds": round(elapsed, 1),
    }


def main():
    parser = argparse.ArgumentParser(description="FareDrop flight deals scanner pipeline")
    parser.add_argument("--scan-only", action="store_true", help="Scan and score only, skip newsletter")
    parser.add_argument("--dry-run", action="store_true", help="Full pipeline without writing to Supabase/Beehiiv")
    args = parser.parse_args()

    result = run_pipeline(scan_only=args.scan_only, dry_run=args.dry_run)

    if "error" in result:
        logger.error(f"Pipeline failed: {result['error']}")
        sys.exit(1)

    logger.info(f"Result: {result}")


if __name__ == "__main__":
    main()
