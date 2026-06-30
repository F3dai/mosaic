# systemd user units

Versioned copies of the user services that run Mosaic's capture + nightly coaching.
Paths assume user `sev`, home `/home/sev`, project at `~/Projects/mosaic` — adjust if different.

## Install

```bash
# 1. Build the frontend (one-time, and after any UI changes)
cd ~/Projects/mosaic/frontend && npm run build

# 2. Install and enable all units
cp ~/Projects/mosaic/systemd/mosaic-*.{service,timer} ~/.config/systemd/user/
systemctl --user daemon-reload
systemctl --user enable --now \
  mosaic-aw-server.service \
  mosaic-awatcher.service \
  mosaic-backend.service \
  mosaic-coach.timer
```

Also mask aw-qt so it doesn't grab port 5600 or start X11 watchers:

```bash
printf '[Desktop Entry]\nType=Application\nHidden=true\n' > ~/.config/autostart/aw-qt.desktop
```

## Open the dashboard

After services are running: **http://127.0.0.1:8000**

The built frontend is served directly from the FastAPI backend — no separate dev server needed.
To pick up UI changes: `cd frontend && npm run build`, then `systemctl --user restart mosaic-backend`.

## Units

| Unit | Role | Starts with |
|---|---|---|
| `mosaic-aw-server.service` | `aw-server-rust` datastore on 127.0.0.1:5600 | `default.target` |
| `mosaic-awatcher.service` | `aw-awatcher` Wayland window+AFK watcher | `graphical-session.target` |
| `mosaic-backend.service` | FastAPI + frontend on 127.0.0.1:8000 | `default.target` |
| `mosaic-coach.service` + `.timer` | nightly coaching run at 23:30 | timer |

The backend and coach units load `~/.config/mosaic/mosaic.env` for `OPENROUTER_API_KEY`.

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
