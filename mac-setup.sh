#!/bin/bash
# Sets this Mac up to scan every 2 hours, on its own, and send the results to the website.
#   Turn it off:  launchctl bootout gui/$(id -u)/com.trendtracker.scan
set -e
REPO=https://github.com/Purabhh/trend-tracker.git
HOME_DIR="$HOME/trend-tracker"
JOB="$HOME/Library/LaunchAgents/com.trendtracker.scan.plist"

command -v git >/dev/null && python3 -c 'import sys; sys.exit(sys.version_info < (3, 9))' 2>/dev/null || {
  echo "This Mac needs Apple's command line tools first. Run:  xcode-select --install"; exit 1; }
if [ -d "$HOME_DIR/.git" ]; then git -C "$HOME_DIR" pull -q --ff-only; else git clone -q "$REPO" "$HOME_DIR"; fi
cd "$HOME_DIR"
git config user.name Purabhh
git config user.email 156032267+Purabhh@users.noreply.github.com
if ! GIT_TERMINAL_PROMPT=0 git push -q --dry-run origin HEAD:refs/heads/live-check 2>/dev/null; then
  echo "GitHub doesn't let this Mac send results yet. Sign in with:  gh auth login"
  echo "Then run:  gh auth setup-git   and run this setup again."; exit 1
fi

mkdir -p "$HOME/Library/LaunchAgents" data
cat > "$JOB" <<P
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0"><dict>
  <key>Label</key><string>com.trendtracker.scan</string>
  <key>ProgramArguments</key><array><string>/bin/bash</string><string>-lc</string>
    <string>cd "$HOME_DIR" &amp;&amp; { git pull -q --ff-only || true; } &amp;&amp; caffeinate -i python3 scan.py --publish</string></array>
  <key>StartInterval</key><integer>7200</integer>
  <key>RunAtLoad</key><true/>
  <key>StandardOutPath</key><string>$HOME_DIR/data/scan.log</string>
  <key>StandardErrorPath</key><string>$HOME_DIR/data/scan.log</string>
</dict></plist>
P
launchctl bootout "gui/$(id -u)/com.trendtracker.scan" 2>/dev/null || true
launchctl bootstrap "gui/$(id -u)" "$JOB"
echo "Done. The first scan is running now and takes several minutes."
echo "See how it's going:  tail -f $HOME_DIR/data/scan.log"
pmset -g | grep -qE '^ *sleep +0' || echo "This Mac is set to go to sleep, which pauses scanning. Turn that off in System Settings > Energy."
