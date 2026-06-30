# systemd user units

Versioned copies of the user services that run Mosaic's capture + nightly coaching.
Paths assume user `sev`, home `/home/sev`, project at `~/Projects/mosaic` — adjust if different.

## Install

```bash
cp systemd/mosaic-*.{service,timer} ~/.config/systemd/user/
systemctl --user daemon-reload
systemctl --user enable --now mosaic-aw-server.service mosaic-awatcher.service mosaic-coach.timer
```

Also mask aw-qt so it doesn't grab port 5600 or launch the X11 watchers:

```bash
printf '[Desktop Entry]\nType=Application\nHidden=true\n' > ~/.config/autostart/aw-qt.desktop
```

## Units

| Unit | Role |
|---|---|
| `mosaic-aw-server.service` | `aw-server-rust` datastore on 127.0.0.1:5600 |
| `mosaic-awatcher.service` | `aw-awatcher` Wayland window+AFK watcher |
| `mosaic-coach.service` + `.timer` | nightly coaching run (23:30) reading the live store |

The coach unit loads `~/.config/mosaic/mosaic.env` for `OPENROUTER_API_KEY`.
Check the schedule with `systemctl --user list-timers 'mosaic*'`.
