# launchd user agents (macOS)

macOS equivalents of the systemd units in `../systemd/`. On macOS the
ActivityWatch.app bundle runs the server *and* the window/AFK watchers itself,
so only Mosaic's own services are needed here:

| Agent | Role | Schedule |
|---|---|---|
| `ai.mosaic.backend.plist` | FastAPI + frontend on 127.0.0.1:6969 | RunAtLoad + KeepAlive |
| `ai.mosaic.screen.plist` | screen capture + OCR → AW bucket (`mosaic capture`) | RunAtLoad, restart on failure |
| `ai.mosaic.coach.plist` | nightly coaching run | daily 23:30 |
| `ai.mosaic.nudge.plist` | midday desktop check-in (activity vs. plan) | daily 13:00 |
| `ai.mosaic.weekly.plist` | weekly review (one change for next week) | Sunday 18:00 |
| `ai.mosaic.reflect.plist` | daily AI-collaboration reflection (Claude Code sessions) | daily 23:45 |

launchd does **not** expand `%h` or `~` — every plist uses the placeholder
`/Users/USERNAME`. Replace it with your real home directory before installing:

```bash
sed -i '' "s|/Users/USERNAME|$HOME|g" ~/Projects/mosaic/launchd/*.plist
```

## Install

```bash
# 0. System dependencies (one-time)
brew install --cask activitywatch   # bundles aw-server + window/AFK watchers
brew install tesseract              # OCR for screen capture
curl -LsSf https://astral.sh/uv/install.sh | sh   # if uv isn't installed yet

# 1. Backend deps + frontend build
cd ~/Projects/mosaic/backend && uv sync
cd ~/Projects/mosaic/frontend && npm run build

# 2. Config files
mkdir -p ~/.config/mosaic
cp ~/Projects/mosaic/config/redaction.toml.example ~/.config/mosaic/redaction.toml
# mosaic.env carries MOSAIC_* settings and LLM keys (e.g. OPENROUTER_API_KEY=...)
touch ~/.config/mosaic/mosaic.env

# 3. Install and load the agents (after replacing /Users/USERNAME, see above)
cp ~/Projects/mosaic/launchd/ai.mosaic.*.plist ~/Library/LaunchAgents/
launchctl load ~/Library/LaunchAgents/ai.mosaic.backend.plist
launchctl load ~/Library/LaunchAgents/ai.mosaic.screen.plist
launchctl load ~/Library/LaunchAgents/ai.mosaic.coach.plist
launchctl load ~/Library/LaunchAgents/ai.mosaic.nudge.plist
launchctl load ~/Library/LaunchAgents/ai.mosaic.weekly.plist
launchctl load ~/Library/LaunchAgents/ai.mosaic.reflect.plist
```

Start ActivityWatch.app once (and add it to Login Items) so the AW server is
on 127.0.0.1:5600. Dashboard: **http://127.0.0.1:6969**.

## Screen-recording permission (TCC)

Screen capture (`mosaic capture`, run by `ai.mosaic.screen`) uses `mss`, which requires the
macOS **Screen Recording** permission for whatever process hosts it: System
Settings → Privacy & Security → Screen Recording → enable your terminal (or
the launchd-spawned binary). Without it, captures fail and are skipped with a
single warning in the log.

To turn capture off, set `capture.screen.enabled = false`. The agent then
exits cleanly, and launchd does not restart it.

## Useful commands

```bash
launchctl list | grep ai.mosaic          # loaded agents
launchctl start ai.mosaic.coach          # run a job now
tail -f ~/Library/Logs/mosaic-backend.log
launchctl unload ~/Library/LaunchAgents/ai.mosaic.backend.plist   # stop/disable
```
