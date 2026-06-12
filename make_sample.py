#!/usr/bin/env python3
"""
Generates realistic sample revenue.json for the Flowryse dashboard.
Run this to see the dashboard working before plugging in your real Stripe key.
"""

import json
import os
from datetime import date, datetime, timezone
from calendar import monthrange

TARGET = 100_000
OUTPUT_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "revenue.json")

today = date.today()
year = today.year
month = today.month
today_day = today.day
last_day = monthrange(year, month)[1]
month_label = today.strftime("%B %Y")

# Realistic Aussie tradie clients — mix of card and bank-transfer
SAMPLE_TRANSACTIONS = [
    # Bank transfers (paid_out_of_band) — these are the ones that disappear if you count charges
    {"customer": "Apex Property Prep",          "rail": "bank_transfer", "lane": "retention", "amount": 1250.00},
    {"customer": "Ashes to Ashes Cremations",   "rail": "bank_transfer", "lane": "growth",    "amount": 1500.00},
    {"customer": "Bang On Roofing",             "rail": "bank_transfer", "lane": "retention", "amount": 1000.00},
    {"customer": "Blue Whale Taxi",             "rail": "bank_transfer", "lane": "growth",    "amount": 2500.00},
    {"customer": "H2O Housewashing",            "rail": "bank_transfer", "lane": "retention", "amount": 1000.00},
    {"customer": "Hilton Roofing",              "rail": "bank_transfer", "lane": "retention", "amount": 1250.00},
    {"customer": "Westcoast Limestone Walls",   "rail": "bank_transfer", "lane": "growth",    "amount": 2500.00},
    {"customer": "FNQ Foundation Feast",        "rail": "bank_transfer", "lane": "growth",    "amount": 1500.00},
    # Card payments
    {"customer": "Feng Shen Zhi Dao",          "rail": "card",          "lane": "retention", "amount": 1000.00},
    {"customer": "Harvest Lane Food",           "rail": "card",          "lane": "retention", "amount": 1250.00},
    {"customer": "B-Enlightened Electrical",    "rail": "card",          "lane": "growth",    "amount": 1500.00},
    {"customer": "Innate Therapies Cairns",     "rail": "card",          "lane": "retention", "amount": 1000.00},
    {"customer": "Neocore Electrical",          "rail": "card",          "lane": "growth",    "amount": 2500.00},
    {"customer": "MEW Car Detailing",           "rail": "card",          "lane": "retention", "amount": 1000.00},
    {"customer": "Le Monde French Tacos",       "rail": "card",          "lane": "growth",    "amount": 1500.00},
    {"customer": "Ozi Concreting",              "rail": "card",          "lane": "growth",    "amount": 2500.00},
    {"customer": "Deluxe Window Cleaning",      "rail": "card",          "lane": "growth",    "amount": 1500.00},
    {"customer": "Jetset Powerwashing",         "rail": "card",          "lane": "growth",    "amount": 1500.00},
    {"customer": "All Kleen Supplies",          "rail": "card",          "lane": "growth",    "amount": 1000.00},
    {"customer": "Robin Roofing",               "rail": "card",          "lane": "retention", "amount": 1250.00},
]

# Spread transactions across the days we've had so far this month
# Weight earlier days more so the streak looks realistic
import random
random.seed(42)

days_so_far = list(range(1, today_day + 1))

transactions = []
for i, tx in enumerate(SAMPLE_TRANSACTIONS):
    day = days_so_far[i % len(days_so_far)]
    date_str = f"{year}-{month:02d}-{day:02d}"
    transactions.append({
        "date": date_str,
        "customer": tx["customer"],
        "rail": tx["rail"],
        "lane": tx["lane"],
        "amount": tx["amount"],
        "source": "invoice" if tx["rail"] == "bank_transfer" else random.choice(["invoice", "payment_intent"]),
    })

transactions.sort(key=lambda x: x["date"], reverse=True)

total_collected = round(sum(tx["amount"] for tx in transactions), 2)

by_lane = {
    "growth": round(sum(tx["amount"] for tx in transactions if tx["lane"] == "growth"), 2),
    "retention": round(sum(tx["amount"] for tx in transactions if tx["lane"] == "retention"), 2),
}

by_rail = {
    "card": round(sum(tx["amount"] for tx in transactions if tx["rail"] == "card"), 2),
    "bank_transfer": round(sum(tx["amount"] for tx in transactions if tx["rail"] == "bank_transfer"), 2),
}

# Daily totals
daily_totals = {}
for d in range(1, last_day + 1):
    key = f"{year}-{month:02d}-{d:02d}"
    daily_totals[key] = 0.0

for tx in transactions:
    if tx["date"] in daily_totals:
        daily_totals[tx["date"]] = round(daily_totals[tx["date"]] + tx["amount"], 2)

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
    "transactions": transactions,
}

with open(OUTPUT_FILE, "w") as f:
    json.dump(payload, f, indent=2)

print(f"Sample revenue.json written to: {OUTPUT_FILE}")
print(f"Total collected: ${total_collected:,.2f} AUD ({len(transactions)} transactions)")
print(f"Bank transfer: ${by_rail['bank_transfer']:,.2f}  |  Card: ${by_rail['card']:,.2f}")
print(f"Growth (Brady): ${by_lane['growth']:,.2f}  |  Retention (Jackson): ${by_lane['retention']:,.2f}")
print(f"On pace: {'Yes' if on_pace else 'No — behind'}")
print(f"\nOpen dashboard.html in your browser to see it.")
