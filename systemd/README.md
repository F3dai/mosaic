# systemd user units

Versioned copies of the user services that run Mosaic's capture + nightly coaching.
The units use systemd specifiers (`%h` for your home dir) and assume the repo is at
`~/Projects/mosaic` — adjust the `WorkingDirectory`/paths if you cloned it elsewhere.

On macOS, use the LaunchAgents in [`../launchd/README.md`](../launchd/README.md) instead.

## Install

```bash
# 0. System dependencies (one-time)
sudo pacman -S grim tesseract tesseract-data-eng

# 1. Build the frontend (one-time, and after any UI changes)
cd ~/Projects/mosaic/frontend && npm run build

# 2. Install and enable all units
cp ~/Projects/mosaic/systemd/mosaic-*.{service,timer} ~/.config/systemd/user/
systemctl --user daemon-reload
systemctl --user enable --now \
  mosaic-aw-server.service \
  mosaic-awatcher.service \
  mosaic-backend.service \
  mosaic-screen.service \
  mosaic-coach.timer \
  mosaic-nudge.timer \
  mosaic-weekly.timer \
  mosaic-reflect.timer
```

Also mask aw-qt so it doesn't grab port 5600 or start X11 watchers:

```bash
printf '[Desktop Entry]\nType=Application\nHidden=true\n' > ~/.config/autostart/aw-qt.desktop
```

## Open the dashboard

After services are running: **http://127.0.0.1:6969**

The built frontend is served directly from the FastAPI backend — no separate dev server needed.
To pick up UI changes: `cd frontend && npm run build`, then `systemctl --user restart mosaic-backend`.

## Units

| Unit | Role | Starts with |
|---|---|---|
| `mosaic-aw-server.service` | `aw-server-rust` datastore on 127.0.0.1:5600 | `default.target` |
| `mosaic-awatcher.service` | `aw-awatcher` Wayland window+AFK watcher | `graphical-session.target` |
| `mosaic-backend.service` | FastAPI + frontend on 127.0.0.1:6969 | `default.target` |
| `mosaic-screen.service` | AT-SPI + OCR screen capture → AW bucket | `graphical-session.target` |
| `mosaic-coach.service` + `.timer` | nightly coaching run at 23:30 | timer |
| `mosaic-nudge.service` + `.timer` | midday desktop check-in (activity vs. plan) at 13:00 | timer |
| `mosaic-weekly.service` + `.timer` | weekly review (one change for next week), Sun 18:00 | timer |
| `mosaic-reflect.service` + `.timer` | daily AI-collaboration reflection (Claude Code sessions), 23:45 | timer |

The backend and coach units load `~/.config/mosaic/mosaic.env` (LLM provider config).

## Useful commands

```bash
# Status at a glance
systemctl --user status 'mosaic*' --no-pager

# Tail logs
journalctl --user -fu mosaic-backend.service
journalctl --user -fu mosaic-awatcher.service

# Next scheduled coach run
systemctl --user list-timers 'mosaic*'

# Restart after code change
systemctl --user restart mosaic-backend.service
```
