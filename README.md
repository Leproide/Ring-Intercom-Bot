# Ring Intercom Bot

[Italiano 🇮🇹](README.IT.md) · [Changelog](CHANGELOG.md) · [Security](SECURITY.md)

![Python](https://img.shields.io/badge/Python-3.11%2F3.12-blue) ![Windows](https://img.shields.io/badge/Windows-supported-blue) ![Linux](https://img.shields.io/badge/Linux-supported-orange) ![Docker](https://img.shields.io/badge/Docker-supported-blue) ![License](https://img.shields.io/badge/License-GPLv3-green)

[![Tests](https://github.com/Leproide/Ring-Intercom-Bot/actions/workflows/tests.yml/badge.svg)](https://github.com/Leproide/Ring-Intercom-Bot/actions/workflows/tests.yml) [![Security](https://github.com/Leproide/Ring-Intercom-Bot/actions/workflows/security.yml/badge.svg)](https://github.com/Leproide/Ring-Intercom-Bot/actions/workflows/security.yml) [![Release](https://github.com/Leproide/Ring-Intercom-Bot/actions/workflows/docker-publish.yml/badge.svg)](https://github.com/Leproide/Ring-Intercom-Bot/actions/workflows/docker-publish.yml)

Self-hosted Telegram access controller for your own Ring Intercom devices. Open your building entrance, grant and revoke access, and receive doorbell notifications from a private Telegram chat. Inspired by [Broadlink-Gate-Bot](https://github.com/Leproide/Broadlink-Gate-Bot), independently implemented in Python.

No Home Assistant, MQTT, inbound ports or public web server required. Internet access, Telegram and Ring's cloud are required. The Ring integration uses an unofficial API; this is beta software, not an emergency access system.

## Contents

- [Features](#features)
- [Installation](#installation)
- [Using the bot](#using-the-bot)
- [Permissions and security](#permissions-and-security)
- [Configuration and state](#configuration-and-state)
- [Upgrade and Docker migration](#upgrade-and-docker-migration)
- [Troubleshooting](#troubleshooting)
- [Tests and limitations](#tests-and-limitations)
- [CI/CD and releases](#cicd-and-releases)
- [License](#license)

## Features

- Persistent Telegram reply keyboard with **🚪 Open** and **🏠 Menu** below the chat input; no need to scroll back to an old message.
- Immediate opening with one tap; no confirmation dialog. Single intercom selected automatically; configurable global default for multiple devices.
- Graphical Telegram administration: approve/deny requests, list users, inspect and remove them (removal requires confirmation).
- Permanent, 24-hour, 7-day and one-attempt guest access (within 24 hours); expiry and quota enforced before dispatch.
- Optional Ring doorbell/unlock push notifications, opening directly from fresh doorbell notifications, individual notification preferences.
- Opening history with user name, username when known, numeric ID, door, outcome and Italian date/time (`DD/MM/YYYY HH:MM:SS CET/CEST`, Europe/Rome). History survives removal of a user.
- Device status and battery when reported by Ring; maintenance mode; rotating application logs.
- Persistent SQLite permissions, cooldowns and duplicate protection. Guided Ring login with 2FA and token refresh; no Ring password saved.
- Telegram networking: explicit timeouts, startup retries, automatic long-poll recovery by the Telegram library, and bounded callback acknowledgement retry. No application-level retry of a dispatched opening.
- Windows, Linux, Docker Compose, systemd and optional NSSM deployment; Italian/English bot interface.

## Installation

Use Python 3.11 or 3.12, or Docker with Compose v2. Create a dedicated bot using [@BotFather](https://t.me/BotFather), obtain your own numeric Telegram user ID from a trusted source, and verify that the Ring account can already open your intercom in the official app. Enable 2FA on both accounts. Keep the bot token private.

### Windows (PowerShell)

Extract the release into a private folder, open PowerShell there, then run:

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File .\Install.ps1
powershell -NoProfile -ExecutionPolicy Bypass -File .\Run.ps1
```

Alternatively, create the environment and run manually:

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe ring_bot.py setup
.\.venv\Scripts\python.exe ring_bot.py run
```

For automatic restart/startup, use [NSSM](https://nssm.cc/) (installed separately). Stop the foreground instance first, then in elevated PowerShell:

```powershell
$Root = (Resolve-Path .).Path
nssm install RingIntercomBot "$Root\.venv\Scripts\python.exe" "ring_bot.py run"
nssm set RingIntercomBot AppDirectory "$Root"
nssm set RingIntercomBot Start SERVICE_AUTO_START
nssm set RingIntercomBot AppExit Default Restart
```

In Services (`services.msc`), set the service's Log On account to a dedicated low-privilege local account, grant it read/execute access to the project and modify access to `data`, and restrict the state folder's NTFS ACL to trusted administrators and that account. Then `nssm start RingIntercomBot`.

### Linux (Debian / Ubuntu)

```bash
sudo apt update && sudo apt install -y python3 python3-venv
bash install.sh
bash run.sh
```

Run as an ordinary user, not root. `data` must be private (`chmod 700 data`). On Fedora install Python and pip using `sudo dnf install python3 python3-pip`; use the same scripts with a supported Python version.

### Linux systemd

For a new deployment, from the extracted project directory:

```bash
sudo useradd --system --user-group --home-dir /var/lib/ring-intercom-bot --shell /usr/sbin/nologin ringbot
sudo install -d -m 755 /opt/ring-intercom-bot
sudo cp ring_bot.py ring_client.py permissions.py requirements.txt /opt/ring-intercom-bot/
sudo python3 -m venv /opt/ring-intercom-bot/.venv
sudo /opt/ring-intercom-bot/.venv/bin/python -m pip install -r /opt/ring-intercom-bot/requirements.txt
sudo install -d -o ringbot -g ringbot -m 700 /var/lib/ring-intercom-bot
sudo -u ringbot env RINGBOT_DATA_DIR=/var/lib/ring-intercom-bot /opt/ring-intercom-bot/.venv/bin/python /opt/ring-intercom-bot/ring_bot.py setup
sudo install -m 644 deploy/ring-intercom-bot.service /etc/systemd/system/ring-intercom-bot.service
sudo systemctl daemon-reload
sudo systemctl enable --now ring-intercom-bot
sudo journalctl -u ring-intercom-bot -f
```

Skip `useradd` if the dedicated account exists. If migrating an existing setup, stop it, back up and copy its entire state to `/var/lib/ring-intercom-bot`, set ownership to `ringbot:ringbot`, and skip setup. The included service restarts on failure.

### Docker Compose (Windows Docker Desktop / Linux)

The default is a `./data:/data` bind mount. No Docker state volumes are created. Keep this directory next to the Compose file. For a new installation, first create `data`.

Windows (PowerShell):

```powershell
New-Item -ItemType Directory -Force ./data | Out-Null
```

Linux (Bash, local filesystem):

```bash
mkdir -p data
sudo chown -R 10001:10001 ./data
sudo chmod 700 ./data
printf 'RINGBOT_STATE_PERMISSIONS=posix\n' >> .env
```

If `.env` already contains that key, update it instead of appending a duplicate. On either system:

```bash
docker compose build
docker compose run --rm ringbot setup
docker compose up -d
docker compose logs -f
```

If already configured, skip `setup`. The container uses UID 10001, no Linux capabilities, a read-only root filesystem and no published ports. `docker compose down` does not delete the host directory. The default Docker `host-acl` policy attempts mode 0700; if the mount cannot enforce it, the app warns and verifies actual write access. On Windows protect `data` with private NTFS ACLs, which the container cannot verify. On Linux use `posix` to enforce mode 0700 in Docker as well. Native Linux remains strict. Do not use SMB/NFS network filesystems for SQLite: locking and WAL may not work correctly.

### Prebuilt container (GHCR)

Official project images are published on version-tag releases at `ghcr.io/leproide/ring-intercom-bot` for `linux/amd64` and `linux/arm64` (including 64-bit Raspberry Pi OS). Download `docker-compose.ghcr.yml` from a release or the repository. Prepare `data` and host permissions exactly as above. No named volume is used.

For a new installation:

```bash
docker compose -f docker-compose.ghcr.yml pull
docker compose -f docker-compose.ghcr.yml run --rm ringbot setup
docker compose -f docker-compose.ghcr.yml up -d
docker compose -f docker-compose.ghcr.yml logs -f
```

For an already configured bot, stop the old deployment first, back up `data`, then skip setup. Use the same Compose project directory and run:

```bash
docker compose down
docker compose -f docker-compose.ghcr.yml pull
docker compose -f docker-compose.ghcr.yml up -d
```

For subsequent updates use `pull` and `up -d` with the GHCR Compose file. `latest` refers to the most recently published numeric release tag (still beta while the project is pre-1.0); set `RINGBOT_IMAGE_TAG=0.3.5` in `.env` to select this exact version instead. Versioned tags are recommended for controlled updates; use an image digest for immutable deployment. Both Compose variants use the same host state and must not run concurrently. On Docker Desktop keep `data` on a trusted local filesystem with restrictive host ACLs; on native Linux use `RINGBOT_STATE_PERMISSIONS=posix` as described above.

The image becomes anonymously pullable once the maintainer makes the GHCR package public. Until then, a permitted GitHub account must authenticate to GHCR. A registry or security check failure can delay publication; check the release workflow before using the image.

### Initial setup

The wizard asks for the BotFather token, numeric admin ID, Ring email, password and 2FA if needed, allowed intercom device IDs, optional default and language (`it`/`en`). Password and token input are hidden. The administrator must select only devices intended for sharing. Start the bot and send `/start` privately. Test status, an authorized opening with someone present at the door, an unauthorized request, revocation and maintenance before sharing access.

## Using the bot

After upgrading, send `/start` once in the private chat to install the persistent reply keyboard. **🚪 Open** sends a fresh text command and opens the only or default intercom immediately, without confirmation. With multiple doors and no default, it displays the door selection. **🏠 Menu** opens the existing inline menu, including administration for the admin. The reply keyboard remains available when messages or notifications arrive (visibility is ultimately controlled by the Telegram client).

Users without access see **🔑 Request access** instead of **🚪 Open**. Approval and revocation update the keyboard; a one-attempt guest receives the request-access keyboard after consuming the attempt. Expired users may still see an old keyboard until they interact with the bot, but every opening is reauthorized at dispatch. The same stale-message, cooldown, replay, quota and maintenance checks apply to the persistent button.

| Command / button | Behavior |
|---|---|
| `/start`, `/menu`, 🏠 Menu | Install/refresh the persistent keyboard and show the main menu appropriate to your permissions |
| `/id` | Your numeric Telegram ID |
| `/open`, `apri`, `open`, `🚪`, `🔓`, 🚪 Open, Open door | Open the default door immediately; otherwise select one |
| Other doors | Select and immediately open a different configured door |
| `/status`, Status | Ring connection status, battery if supplied, live push status, last received event and personal notification preference (non-guests) |
| `/request`, 🔑 Request access | Ask the administrator for access |
| Notifications ON/OFF | Toggle your notifications (admin and permanent users) |
| Users / Requests | Admin: inspect, approve, deny or remove users |
| Audit | Admin: paginated opening attempts, latest first |
| Maintenance | Admin: enable/disable all openings through this bot |
| Default door | Admin: set the default for everyone or always ask |

Text opening commands older than 60 seconds are rejected to reduce delayed openings after outages. New doorbell notification buttons expire after two minutes; older versions' opening callbacks are rejected. Send `/start` after upgrading. The main menu remains reusable; the administrator should protect the Telegram account against unauthorized access.

A single device is always selected automatically. For multiple devices, the default is shared by all users and saved in SQLite. Other doors remain available from the menu. There are no per-door ACLs yet.

User removal requires confirmation, revokes access and clears pending requests; past opening history remains. Removed users may request access again. The administrator cannot be removed. Requests expire after 24 hours, with a minimum 60-second interval between submissions by the same user (including after a denial).

Maintenance blocks **all new openings through the bot, including the administrator**, without removing users or stopping the bot. Status, notifications and administration remain available; expiry timers continue. The switch is persistent and audited. It does not disable the official Ring app or cancel commands already dispatched.

A positive Ring response means the API accepted the request, not that a physical door sensor confirmed opening. Uncertain results must be checked before retrying. Ring-originated events do not reliably identify the actor; the opening log excludes them to avoid misleading duplicate entries. Old history without stored names may display a historical current name or ID only.

## Permissions and security

| Capability | Admin | Permanent | Guest | Unknown |
|---|---|---|---|---|
| Open configured doors | Yes | Yes | Yes, while valid | No |
| Status | Yes | Yes | Yes | No |
| Notifications | Opt-in | Opt-in | No | No |
| Approve, remove, audit, maintenance, default door | Yes | No | No | No |
| Request access | — | — | After expiry | Yes |

Authorization uses numeric Telegram IDs, not usernames, and is checked in private chats. Default cooldowns: 10 seconds globally and 30 seconds per user. Opening reservations and duplicate event IDs are persisted atomically in SQLite. One-attempt access is consumed before dispatch and not refunded on uncertain outcomes. An acknowledgement failure is retried once; if still unsuccessful, the callback is rejected. No application-level automatic replay of opening commands.

The database binds the administrator and device list. Changing the device scope or administrator requires a fresh state directory and new approvals; never reuse an authorization database for another entrance. On the first upgrade of a legacy DB, verify the existing configured IDs before starting.

Use a trusted host, protected accounts and restricted filesystem permissions. Tokens are stored locally in plaintext; encrypt the disk and backups if needed. The bot does not revoke separate official Ring app permissions. See [SECURITY.md](SECURITY.md).

## Configuration and state

`config.example.json` is a template, not a working config. Setup creates `data/config.json`. Stop the bot before editing.

| Key | Purpose / default |
|---|---|
| `admin_id` | Numeric Telegram administrator ID (required) |
| `device_ids` | Allowed Ring API device IDs (required) |
| `default_device_id` | `null` or allowed ID; persisted Telegram setting takes priority |
| `language` | `it` or `en` |
| `push_notifications` | `true`: register and maintain Ring/FCM notifications with automatic reconnection |
| `global_cooldown_seconds` | `10` (1–3600) |
| `user_cooldown_seconds` | `30` (1–3600) |

`RINGBOT_DATA_DIR` overrides the state directory; `RINGBOT_TOKEN` overrides the saved Telegram token. Do not pass credentials as command-line arguments. State files include `config.json`, `telegram-token.json`, `ring-token.json`, optional `ring-push.json`, `permissions.sqlite3` (plus WAL/SHM), `instance.lock` and `bot.log` with rotated copies. Treat all as private. On Linux use mode 0700 for the directory; on Windows restrict NTFS ACLs. The runtime lock prevents two processes using the same state directory; never run two copies with the same Telegram token, even with separate directories.

Back up the entire state directory with the bot stopped. Restore the entire matching backup, not only the DB or token. To rotate credentials stop the bot, revoke compromised credentials in their services and run setup again with the same admin/device scope. Review preferences afterward; setup rewrites base config values.

## Upgrade and Docker migration

### Upgrade from v0.1.0–v0.3.1

Stop the bot/service and back up the entire state. Replace source files with the release, retaining `data`, `.venv` and your customized Compose mount/service settings. Update dependencies and restart:

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
powershell -NoProfile -ExecutionPolicy Bypass -File .\Run.ps1
```

```bash
.venv/bin/python -m pip install -r requirements.txt
bash run.sh
```

For an existing Docker bind mount, retain `./data` and run `docker compose up -d --build`. If previously using a named volume, stop the bot, back up and copy all volume state into host `data` first; do not delete the old volume. For systemd update the files under `/opt/ring-intercom-bot`, install dependencies in its virtual environment, then `sudo systemctl restart ring-intercom-bot`. Do not rerun setup for an upgrade. Send `/start` for a new menu. SQLite migrations run automatically; make a backup before upgrade or rollback.

### Move an existing native setup to Docker (no new login)

Stop the native instance and backup `data`. If the service uses a custom data location, copy that entire directory into `./data` first. The default Compose file already mounts `./data`. On Linux, use the `posix` policy described above and grant the container UID 10001 ownership (this changes host ownership):

```bash
sudo chown -R 10001:10001 ./data
sudo chmod 700 ./data
```

On Windows Docker Desktop, restrict the host ACL and allow Docker access to the folder; POSIX ownership commands are not needed. In either shell run:

```bash
docker compose up -d --build
docker compose logs -f
```

The legacy `compose.bind.yml` is retained only for compatibility and is no longer needed. Do not run `setup`, since existing tokens, permissions, history and preferences are already in the mounted folder. Copy state only while stopped; do not run native and Docker instances simultaneously.

## Troubleshooting

| Symptom | Action |
|---|---|
| Telegram polling network error | Check internet/DNS/proxy/firewall to `api.telegram.org:443`. Runtime polling is retried by PTB. Check the log; startup has five bootstrap retries. Use service/container restart policies for fatal failures. |
| Callback acknowledgement failed | The bot retries acknowledgement once; if unsuccessful, no opening is dispatched by that callback. Try again after connectivity returns. |
| Bot not responding, `Conflict` | Stop another instance using the same token; make sure no other webhook/poller is managing it. |
| Opening uncertain / timeout | Inspect the physical door before trying again. Do not replay requests automatically. |
| Push RECONNECTING / missing doorbell alerts | Check `push_notifications`, personal notification preference, outbound Ring/FCM connectivity (including TCP 5228–5230), and `docker compose logs -f`. Registration is retried automatically. If the previous FCM cache is unusable, stop the bot, rename only `data/ring-push.json`, and restart to register again. Do not delete `ring-token.json`. CONNECTED does not guarantee delivery of every event. |
| Ring not available | Test the official Ring app, credentials, internet and device compatibility. Some entrances require a recent ring. |
| Old buttons rejected | Send `/start` and use the fresh menu. |
| Docker requests setup unexpectedly | Verify the Compose project and `/data` mount; check `docker compose config`. Do not overwrite or reinitialize the old state. |
| Permission denied / data directory | Check ownership, UID 10001 for Docker and private host ACLs. On Windows Docker Desktop use the default `host-acl` policy and verify Docker can write to the local host directory. |
| `State directory must be private` | Use v0.3.1 or later with the default bind mount on Windows; on Linux set ownership and mode 0700. |

Logs: `data/bot.log` (native), `docker compose logs -f` (Docker), `journalctl -u ring-intercom-bot -f` (systemd). Error logs distinguish polling from handler failures and avoid printing raw exception strings. Do not share logs or config without reviewing sensitive information.

## Tests and limitations

```bash
python -m unittest discover -s tests -v
python -m compileall -q ring_bot.py ring_client.py permissions.py
python -m pip install pip-audit
python -m pip_audit -r requirements.txt
```

81 local tests passed for v0.3.5, including 12 new simulated quick-keyboard tests. Ring unlock and doorbell notifications were confirmed by the maintainer on physical hardware with v0.3.4. The new persistent keyboard has been tested with simulated Telegram updates; live Telegram rendering, dependency installation in the packaging environment and the new release CI have not been verified. This release requires OAuthLib >=4.0.1 and removes the historical scanner exceptions; see [SECURITY.md](SECURITY.md).

Pinned direct dependencies: `ring-doorbell==0.11.0`, `oauthlib>=4.0.1,<5`, `python-telegram-bot==22.6`; transitive dependencies and timezone data are not fully locked. Push registration is retried in the background with backoff; the library recovers disconnected receivers. Delivery depends on Ring/FCM. There is no history-polling fallback. Ring APIs are unofficial and subject to change. The bot has no per-device ACLs or physical opening sensor. Keep a separate means of entry.

## CI/CD and releases

- `tests.yml`: Windows/Linux, Python 3.11/3.12; real dependency import and unit tests.
- `security.yml`: `pip-audit` and Trivy; runs on main pushes, pull requests, weekly and on demand. Trivy blocks fixable HIGH/CRITICAL image findings; unfixed findings and lower severities are not release gates. `pip-audit` checks resolved Python dependencies. Both scanners block findings according to the policy above; the v0.3.3 OAuthLib exceptions have been removed. The Docker build applies available Debian package updates.
- `docker-publish.yml`: pushing a numeric `vMAJOR.MINOR.PATCH` tag runs both workflows, builds and smoke-tests AMD64 and ARM64, scans both actual images and only then pushes them to GHCR. Publishes architecture tags, the version, minor and `latest` manifest tags, and creates a GitHub Release with a Git-tracked source ZIP and SHA-256 checksum. Publish tags in increasing version order, since `latest` and minor aliases follow the latest successful publication. No separate personal access token is required; the publishing jobs use scoped `GITHUB_TOKEN` permissions.
- Dependabot ordinary version-update PRs are disabled (`open-pull-requests-limit: 0`); security-update PRs may still be opened if enabled in the repository.

Maintainer: push clean sources to `main`, check the workflows, then create and push the next version tag. Do not tag from a live installation containing state. After the first successful publication, open the repository's Packages section, choose the image and make its visibility public in Package settings. If any gate fails, review the logs, fix the cause and publish a new version rather than disabling the checks. No Ring or Telegram secrets are needed for CI. See [RELEASING.md](RELEASING.md).

## License

GPL-3.0-only for the project's original code. [python-ring-doorbell](https://github.com/python-ring-doorbell/python-ring-doorbell) (LGPL-3.0-or-later) and [python-telegram-bot](https://github.com/python-telegram-bot/python-telegram-bot) are external dependencies. Not affiliated with Ring, Amazon or Telegram.
