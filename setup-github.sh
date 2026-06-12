#!/bin/bash
# Flowryse Revenue Dashboard — GitHub setup
# Run this ONCE after creating your GitHub repo.
# It creates the secret Gist, patches dashboard.html with the Gist URL,
# and tells you exactly what to do next.

set -e

echo ""
echo "Flowryse Revenue Dashboard — GitHub Setup"
echo "=========================================="
echo ""
echo "You need a GitHub Personal Access Token with these scopes:"
echo "  - gist  (to create and update the revenue Gist)"
echo ""
echo "Create one at: https://github.com/settings/tokens/new"
echo "  Token name: flowryse-revenue"
echo "  Expiration: No expiration (or 1 year)"
echo "  Scopes: check 'gist' only"
echo ""
read -p "Paste your GitHub Personal Access Token: " GITHUB_TOKEN
echo ""

if [ -z "$GITHUB_TOKEN" ]; then
  echo "No token provided. Exiting."
  exit 1
fi

# Get GitHub username from the token
echo "Verifying token..."
GITHUB_USER=$(curl -s -H "Authorization: token $GITHUB_TOKEN" https://api.github.com/user | python3 -c "import sys,json; print(json.load(sys.stdin).get('login',''))")
if [ -z "$GITHUB_USER" ]; then
  echo "ERROR: Could not verify token. Check it's valid and has 'gist' scope."
  exit 1
fi
echo "  Authenticated as: $GITHUB_USER"

# Create the secret Gist
echo ""
echo "Creating secret Gist for revenue data..."
GIST_RESPONSE=$(curl -s -X POST \
  -H "Authorization: token $GITHUB_TOKEN" \
  -H "Content-Type: application/json" \
  -d '{
    "description": "Flowryse revenue data — do not share this URL",
    "public": false,
    "files": {
      "revenue.json": {
        "content": "{\"month\": \"setup\", \"total_collected\": 0, \"note\": \"will be overwritten on first sync\"}"
      }
    }
  }' \
  https://api.github.com/gists)

GIST_ID=$(echo "$GIST_RESPONSE" | python3 -c "import sys,json; print(json.load(sys.stdin).get('id',''))")
GIST_RAW_URL="https://gist.githubusercontent.com/$GITHUB_USER/$GIST_ID/raw/revenue.json"

if [ -z "$GIST_ID" ]; then
  echo "ERROR: Failed to create Gist."
  echo "$GIST_RESPONSE"
  exit 1
fi
echo "  Gist created: $GIST_ID"
echo "  Raw URL: $GIST_RAW_URL"

# Patch dashboard.html with the Gist URL
SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
DASHBOARD="$SCRIPT_DIR/dashboard.html"

python3 - << PYEOF
import re
with open('$DASHBOARD') as f:
    html = f.read()
patched = re.sub(r'data-revenue-url="[^"]*"', 'data-revenue-url="$GIST_RAW_URL"', html)
with open('$DASHBOARD', 'w') as f:
    f.write(patched)
print("  dashboard.html patched with Gist URL")
PYEOF

echo ""
echo "=========================================="
echo "  Gist created. Now do these 5 steps:"
echo "=========================================="
echo ""
echo "1. Create a public GitHub repo (if not already done):"
echo "   https://github.com/new"
echo "   Name it: flowryse-revenue-dashboard"
echo "   Visibility: Public"
echo "   Do NOT initialise with README"
echo ""
echo "2. Push this folder to the repo:"
echo "   cd $SCRIPT_DIR"
echo "   git add -A"
echo "   git commit -m 'Add revenue dashboard + GitHub Actions sync'"
echo "   git remote add origin https://github.com/$GITHUB_USER/flowryse-revenue-dashboard.git"
echo "   git push -u origin main"
echo "   (if 'main' branch doesn't exist yet, try: git push -u origin HEAD:main)"
echo ""
echo "3. Add these 3 secrets to your repo:"
echo "   Go to: https://github.com/$GITHUB_USER/flowryse-revenue-dashboard/settings/secrets/actions/new"
echo ""
echo "   Name: STRIPE_API_KEY"
echo "   Value: (your Stripe restricted key — rk_live_...)"
echo ""
echo "   Name: GIST_TOKEN"
echo "   Value: $GITHUB_TOKEN"
echo ""
echo "   Name: GIST_ID"
echo "   Value: $GIST_ID"
echo ""
echo "4. Enable GitHub Pages:"
echo "   Go to: https://github.com/$GITHUB_USER/flowryse-revenue-dashboard/settings/pages"
echo "   Source: Deploy from a branch"
echo "   Branch: main  /  (root)"
echo "   Click Save"
echo ""
echo "5. Trigger the first sync manually:"
echo "   Go to: https://github.com/$GITHUB_USER/flowryse-revenue-dashboard/actions"
echo "   Click 'Revenue Sync' → 'Run workflow' → 'Run workflow'"
echo ""
echo "Your dashboard will be live at:"
echo "  https://$GITHUB_USER.github.io/flowryse-revenue-dashboard/"
echo ""
echo "Bookmark that URL on your phone. Syncs every 15 min, 24/7, no Mac needed."
echo ""

# Save the config for reference
cat > "$SCRIPT_DIR/.github-setup-output.txt" << EOF
GitHub User:   $GITHUB_USER
Gist ID:       $GIST_ID
Gist raw URL:  $GIST_RAW_URL
Dashboard URL: https://$GITHUB_USER.github.io/flowryse-revenue-dashboard/
EOF
echo "(Saved config to .github-setup-output.txt)"
echo ""
