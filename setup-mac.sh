#!/bin/bash
# Flowryse Revenue Sync — macOS launchd setup
# Run this once after editing the plist with your real Stripe key and folder path.

set -e

PLIST_NAME="com.flowryse.revenue-sync.plist"
SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
PLIST_SRC="$SCRIPT_DIR/$PLIST_NAME"
PLIST_DEST="$HOME/Library/LaunchAgents/$PLIST_NAME"

echo ""
echo "Flowryse Revenue Sync — Setup"
echo "================================"

# 1. Check Python 3
echo ""
echo "Checking Python 3..."
if ! command -v python3 &>/dev/null; then
  echo "  Python 3 is not installed."
  echo "  Run:  brew install python"
  echo "  Then re-run this script."
  exit 1
fi
PYTHON_PATH="$(command -v python3)"
echo "  Found: $PYTHON_PATH ($(python3 --version))"

# 2. Install stripe library
echo ""
echo "Installing stripe Python library..."
pip3 install --quiet stripe
echo "  Done."

# 3. Warn if plist still has placeholder values
if grep -q "YOUR_STRIPE_KEY_HERE" "$PLIST_SRC" || grep -q "/ABSOLUTE/PATH/TO/" "$PLIST_SRC"; then
  echo ""
  echo "  ⚠️  STOP — you haven't edited the plist yet."
  echo ""
  echo "  Open: $PLIST_SRC"
  echo "  and replace:"
  echo "    YOUR_STRIPE_KEY_HERE  →  your real restricted Stripe key (rk_live_...)"
  echo "    /ABSOLUTE/PATH/TO/flowryse-dashboard  →  $SCRIPT_DIR"
  echo ""
  echo "  Also update the python3 path if needed. Your python3 is at:"
  echo "    $PYTHON_PATH"
  echo ""
  read -p "  Have you edited the plist? (y/N) " confirm
  if [[ "$confirm" != "y" && "$confirm" != "Y" ]]; then
    echo "  Aborted. Edit the plist first, then re-run."
    exit 1
  fi
fi

# 4. Copy plist to LaunchAgents
echo ""
echo "Copying plist to ~/Library/LaunchAgents/..."
cp "$PLIST_SRC" "$PLIST_DEST"
echo "  Done: $PLIST_DEST"

# 5. Unload any existing version first (ignore errors if not loaded)
launchctl unload "$PLIST_DEST" 2>/dev/null || true

# 6. Load the agent
echo ""
echo "Loading launchd agent..."
launchctl load "$PLIST_DEST"
echo "  Loaded."

echo ""
echo "================================"
echo "Setup complete."
echo ""
echo "Verify it's running:"
echo "  launchctl list | grep flowryse"
echo "  (you should see com.flowryse.revenue-sync with a PID or 0 exit code)"
echo ""
echo "Check sync logs:"
echo "  tail -f $SCRIPT_DIR/sync.log"
echo "  tail -f $SCRIPT_DIR/sync-error.log"
echo ""
echo "Stop the sync:"
echo "  launchctl unload ~/Library/LaunchAgents/$PLIST_NAME"
echo ""
echo "Restart after editing plist:"
echo "  launchctl unload ~/Library/LaunchAgents/$PLIST_NAME"
echo "  cp $PLIST_SRC ~/Library/LaunchAgents/$PLIST_NAME"
echo "  launchctl load ~/Library/LaunchAgents/$PLIST_NAME"
echo ""
echo "Note: the first run may trigger a macOS permissions prompt — click Allow."
echo ""
