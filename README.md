# Flowryse Revenue Dashboard

Tracks cash collected this month against the $100K target. Pulls **paid invoices** (not charges) so bank-transfer clients marked as paid in Stripe are never missed.

---

## Quick start — sample data first

```bash
cd flowryse-dashboard
pip3 install stripe
python3 make_sample.py       # writes revenue.json with ~$30K of Aussie tradie payments
open dashboard.html          # or drag the file into Chrome/Safari
```

---

## Real Stripe data

### 1. Create a restricted read-only Stripe key

In the Stripe dashboard: **Developers → API keys → Create restricted key**

Grant **Read** access to:
- Invoices
- PaymentIntents
- Customers

Copy the key — it starts with `rk_live_`.

### 2. Run the sync manually

```bash
STRIPE_API_KEY=rk_live_YOUR_KEY python3 sync.py
```

This writes `revenue.json`. Open `dashboard.html` to see real data.

> **Why invoices, not charges?**
> When a client pays by bank transfer, you click "Mark as paid" in Stripe. This sets the invoice to `status=paid` with `paid_out_of_band=true` but creates **no Stripe charge**. Counting charges silently drops every bank-transfer client. `sync.py` pulls `status=paid` invoices, tags them card vs bank_transfer, then de-duplicates any standalone PaymentIntent (payment links, etc.) already covered by an invoice.

---

## Hosted dashboard — runs 24/7, accessible from any device

GitHub Actions syncs Stripe every 15 minutes with no Mac required. Revenue data is stored in a secret (unlisted) GitHub Gist. The dashboard is served via GitHub Pages at a permanent URL.

### One-time setup

**Step 1 — Create a GitHub Personal Access Token**

Go to https://github.com/settings/tokens/new
- Token name: `flowryse-revenue`
- Expiration: No expiration
- Scopes: tick `gist` only

**Step 2 — Run the setup script**

```bash
chmod +x setup-github.sh
./setup-github.sh
```

This creates the secret Gist, patches `dashboard.html` with the Gist URL, and prints the exact commands to push the repo and set secrets.

**Step 3 — Follow the printed instructions** (5 steps, all on github.com)

1. Create a public GitHub repo named `flowryse-revenue-dashboard`
2. Push this folder to it (commands printed by the script)
3. Add 3 repo secrets: `STRIPE_API_KEY`, `GIST_TOKEN`, `GIST_ID`
4. Enable GitHub Pages: Settings → Pages → Branch: main / root
5. Trigger the first sync manually via the Actions tab

Your dashboard will be live at `https://YOUR_USERNAME.github.io/flowryse-revenue-dashboard/` — bookmark it on your phone.

### Monitoring

- View sync runs: `https://github.com/YOUR_USERNAME/flowryse-revenue-dashboard/actions`
- Each run shows the exact invoices and PIs pulled, and any duplicates skipped
- If a sync fails, GitHub emails you automatically

---

## Auto-sync every 15 minutes (macOS launchd)

### Step 1 — Edit the plist

Open `com.flowryse.revenue-sync.plist` and replace:

| Placeholder | Replace with |
|---|---|
| `YOUR_STRIPE_KEY_HERE` | Your `rk_live_...` restricted key |
| `/ABSOLUTE/PATH/TO/flowryse-dashboard` | Real path, e.g. `/Users/hughe/Flowryse-OS/flowryse-dashboard` |

Also check the `python3` path matches your machine: `which python3`

### Step 2 — Run setup

```bash
chmod +x setup-mac.sh
./setup-mac.sh
```

Installs `stripe`, copies the plist to `~/Library/LaunchAgents/`, loads it. Syncs immediately then every 15 minutes.

> **macOS permissions prompt:** the first run may ask for network access. Click Allow.

### Verify it's running

```bash
launchctl list | grep flowryse
```

### Check logs

```bash
tail -f sync.log
tail -f sync-error.log
```

### Stop the sync

```bash
launchctl unload ~/Library/LaunchAgents/com.flowryse.revenue-sync.plist
```

---

## File structure

```
flowryse-dashboard/
├── sync.py                            <- Stripe sync script
├── make_sample.py                     <- Generates sample revenue.json
├── dashboard.html                     <- Self-contained dashboard (no build step)
├── com.flowryse.revenue-sync.plist    <- launchd config (edit before using)
├── setup-mac.sh                       <- One-time macOS setup
├── README.md                          <- This file
├── revenue.json                       <- Written by sync.py (gitignore this)
├── sync.log                           <- Written by launchd
└── sync-error.log                     <- Written by launchd
```

Add `revenue.json`, `sync.log`, and `sync-error.log` to `.gitignore` — they contain live financial data.
