#!/usr/bin/env python3
"""
Flowryse Revenue Sync
Pulls paid invoices + standalone PaymentIntents from Stripe for the current month.
Counts bank-transfer (paid_out_of_band) and card payments — both are included.

De-duplication strategy:
  Invoices are the source of truth. A PI is only counted if:
    1. It has no invoice field set (not linked to any invoice), AND
    2. Its (customer_id, amount_cents) pair doesn't match any counted invoice.
  This handles the case where Stripe fails to cross-link a PI to its invoice
  (e.g. invoice manually marked paid + client also paid via payment link).
"""

import os
import json
import sys
from datetime import datetime, timezone, date
from calendar import monthrange

import stripe

STRIPE_API_KEY = os.environ.get("STRIPE_API_KEY")
if not STRIPE_API_KEY:
    print("ERROR: STRIPE_API_KEY environment variable is not set.", file=sys.stderr)
    sys.exit(1)

stripe.api_key = STRIPE_API_KEY

TARGET = 100_000  # AUD

OUTPUT_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "revenue.json")


def sg(obj, key, default=None):
    """Safe get — works on StripeObject and plain dict alike."""
    try:
        v = obj[key]
        return v if v is not None else default
    except Exception:
        return default


def month_bounds_utc():
    today = date.today()
    start = datetime(today.year, today.month, 1, tzinfo=timezone.utc)
    last_day = monthrange(today.year, today.month)[1]
    end = datetime(today.year, today.month, last_day, 23, 59, 59, tzinfo=timezone.utc)
    return int(start.timestamp()), int(end.timestamp()), today.strftime("%B %Y"), last_day, today.day


def cents_to_aud(amount_cents):
    return round((amount_cents or 0) / 100, 2)


def get_customer_id(obj):
    cust = sg(obj, "customer")
    if not cust:
        return None
    return cust if isinstance(cust, str) else getattr(cust, "id", None)


def customer_name(obj, cache):
    cust_id = get_customer_id(obj)
    if not cust_id:
        return "Unknown"
    if cust_id in cache:
        return cache[cust_id]
    try:
        c = stripe.Customer.retrieve(cust_id)
        name = sg(c, "name") or sg(c, "email") or cust_id
    except Exception:
        name = cust_id
    cache[cust_id] = name
    return name


def classify_lane(obj, obj_type):
    if obj_type == "invoice":
        return "retention" if sg(obj, "subscription") else "growth"
    meta = sg(obj, "metadata") or {}
    if sg(meta, "subscription") or sg(meta, "subscription_id"):
        return "retention"
    return "growth"


def classify_rail(obj, obj_type):
    if obj_type == "invoice":
        return "bank_transfer" if sg(obj, "paid_out_of_band") else "card"
    pm_types = sg(obj, "payment_method_types") or []
    pm_type = pm_types[0] if pm_types else ""
    if "au_becs_debit" in str(pm_type) or "bank" in str(pm_type):
        return "bank_transfer"
    return "card"


def pull_paid_invoices(start_ts, end_ts, customer_cache):
    transactions = []
    invoice_pi_ids = set()          # PI IDs directly linked on the invoice object
    invoice_fingerprints = set()    # (customer_id, amount_cents) — catches unlinked duplicates

    params = {
        "status": "paid",
        "created": {"gte": start_ts, "lte": end_ts},
        "limit": 100,
        "expand": ["data.customer"],
    }

    for inv in stripe.Invoice.list(**params).auto_paging_iter():
        st = sg(inv, "status_transitions")
        paid_at_ts = sg(st, "paid_at") if st else None
        if not paid_at_ts:
            paid_at_ts = sg(inv, "created") or start_ts

        if not (start_ts <= paid_at_ts <= end_ts):
            continue

        amount_cents = sg(inv, "amount_paid") or 0
        if amount_cents <= 0:
            continue

        # Record PI link for de-dup
        pi_id = sg(inv, "payment_intent")
        if pi_id:
            invoice_pi_ids.add(pi_id if isinstance(pi_id, str) else pi_id.id)

        # Record (customer, amount) fingerprint for de-dup
        cust_id = get_customer_id(inv)
        if cust_id:
            invoice_fingerprints.add((cust_id, amount_cents))

        cust_name = customer_name(inv, customer_cache)
        paid_date = datetime.fromtimestamp(paid_at_ts, tz=timezone.utc).strftime("%Y-%m-%d")

        transactions.append({
            "date": paid_date,
            "customer": cust_name,
            "rail": classify_rail(inv, "invoice"),
            "lane": classify_lane(inv, "invoice"),
            "amount": cents_to_aud(amount_cents),
            "source": "invoice",
            "invoice_id": inv.id,
        })

    return transactions, invoice_pi_ids, invoice_fingerprints


def pull_standalone_payment_intents(start_ts, end_ts, invoice_pi_ids, invoice_fingerprints, customer_cache):
    transactions = []
    skipped_duplicates = 0

    params = {
        "created": {"gte": start_ts, "lte": end_ts},
        "limit": 100,
    }

    for pi in stripe.PaymentIntent.list(**params).auto_paging_iter():
        if sg(pi, "status") != "succeeded":
            continue

        # Skip if directly linked to an invoice
        if sg(pi, "invoice"):
            continue

        # Skip if PI ID was captured from an invoice's payment_intent field
        if pi.id in invoice_pi_ids:
            continue

        amount_cents = sg(pi, "amount_received") or sg(pi, "amount") or 0
        if amount_cents <= 0:
            continue

        # Skip if (customer, amount) matches an already-counted invoice —
        # this catches the case where Stripe fails to cross-link the PI to its invoice
        cust_id = get_customer_id(pi)
        if cust_id and (cust_id, amount_cents) in invoice_fingerprints:
            skipped_duplicates += 1
            print(f"  [dedup] skipped PI {pi.id} ${amount_cents/100:.2f} — matches invoice for customer {cust_id}")
            continue

        cust_name = customer_name(pi, customer_cache)
        paid_date = datetime.fromtimestamp(sg(pi, "created") or start_ts, tz=timezone.utc).strftime("%Y-%m-%d")

        transactions.append({
            "date": paid_date,
            "customer": cust_name,
            "rail": classify_rail(pi, "payment_intent"),
            "lane": classify_lane(pi, "payment_intent"),
            "amount": cents_to_aud(amount_cents),
            "source": "payment_intent",
            "payment_intent_id": pi.id,
        })

    if skipped_duplicates:
        print(f"  Skipped {skipped_duplicates} PI(s) as duplicates of invoices")

    return transactions


def build_daily_totals(transactions, year, month, last_day):
    daily = {}
    for d in range(1, last_day + 1):
        key = f"{year}-{month:02d}-{d:02d}"
        daily[key] = 0.0
    for tx in transactions:
        if tx["date"] in daily:
            daily[tx["date"]] = round(daily[tx["date"]] + tx["amount"], 2)
    return daily


def main():
    start_ts, end_ts, month_label, last_day, today_day = month_bounds_utc()
    today = date.today()

    print(f"Syncing revenue for {month_label}...")
    print(f"Month window: {datetime.fromtimestamp(start_ts, tz=timezone.utc).date()} to {datetime.fromtimestamp(end_ts, tz=timezone.utc).date()}")

    customer_cache = {}

    print("Pulling paid invoices...")
    invoice_txns, invoice_pi_ids, invoice_fingerprints = pull_paid_invoices(start_ts, end_ts, customer_cache)
    print(f"  Found {len(invoice_txns)} invoice payments")

    print("Pulling standalone PaymentIntents (de-duped against invoices)...")
    pi_txns = pull_standalone_payment_intents(start_ts, end_ts, invoice_pi_ids, invoice_fingerprints, customer_cache)
    print(f"  Found {len(pi_txns)} standalone PaymentIntent payments (after de-dup)")

    all_txns = invoice_txns + pi_txns
    all_txns.sort(key=lambda x: x["date"], reverse=True)

    total_collected = round(sum(tx["amount"] for tx in all_txns), 2)

    by_lane = {
        "growth": round(sum(tx["amount"] for tx in all_txns if tx["lane"] == "growth"), 2),
        "retention": round(sum(tx["amount"] for tx in all_txns if tx["lane"] == "retention"), 2),
    }
    by_rail = {
        "card": round(sum(tx["amount"] for tx in all_txns if tx["rail"] == "card"), 2),
        "bank_transfer": round(sum(tx["amount"] for tx in all_txns if tx["rail"] == "bank_transfer"), 2),
    }

    daily_totals = build_daily_totals(all_txns, today.year, today.month, last_day)

    days_left = last_day - today_day
    linear_pace = round(TARGET / last_day * today_day, 2)
    on_pace = total_collected >= linear_pace
    need_per_day = round((TARGET - total_collected) / max(days_left, 1), 2) if days_left > 0 else 0.0

    payload = {
        "month": month_label,
        "synced_at": datetime.now(tz=timezone.utc).isoformat(),
        "target": TARGET,
        "total_collected": total_collected,
        "by_lane": by_lane,
        "by_rail": by_rail,
        "daily_totals": daily_totals,
        "pace": {
            "days_elapsed": today_day,
            "days_left": days_left,
            "days_in_month": last_day,
            "linear_pace_target": linear_pace,
            "on_pace": on_pace,
            "need_per_day": need_per_day,
        },
        "transactions": all_txns,
    }

    with open(OUTPUT_FILE, "w") as f:
        json.dump(payload, f, indent=2)

    print(f"\n{'='*50}")
    print(f"  {month_label} Revenue Summary")
    print(f"{'='*50}")
    print(f"  Total collected: ${total_collected:,.2f} AUD")
    print(f"  Target:          ${TARGET:,.2f} AUD")
    print(f"  Gap:             ${TARGET - total_collected:,.2f} AUD")
    print(f"  On pace:         {'YES' if on_pace else 'NO - BEHIND'}")
    print(f"  Need per day:    ${need_per_day:,.2f} AUD")
    print(f"")
    print(f"  By lane:  Growth ${by_lane['growth']:,.2f}  |  Retention ${by_lane['retention']:,.2f}")
    print(f"  By rail:  Card ${by_rail['card']:,.2f}  |  Bank transfer ${by_rail['bank_transfer']:,.2f}")
    print(f"")
    print(f"  Transactions: {len(all_txns)} total ({len(invoice_txns)} invoices + {len(pi_txns)} standalone PIs)")
    print(f"  Saved to: {OUTPUT_FILE}")
    print(f"{'='*50}")


if __name__ == "__main__":
    main()
