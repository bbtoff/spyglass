# Spyglass for Frigate — installation and configuration

*[Français](INSTALLATION.fr.md)* · [Presentation](../README.md)

- [Requirements](#requirements)
- [Unraid](#unraid)
- [Docker or Docker Compose](#docker-or-docker-compose)
- [Variables](#variables)
- [Accounts and rights](#accounts-and-rights)
- [Phone notifications](#phone-notifications)
- [House: away / home (Home Assistant)](#house-away--home-home-assistant)
- [Wall screen: kiosk link](#wall-screen-kiosk-link)
- [Search by description](#search-by-description)
- [PTZ, sound and intercom](#ptz-sound-and-intercom)
- [Blurring exports](#blurring-exports)
- [Access from the Internet](#access-from-the-internet)
- [Files in /config](#files-in-config)
- [Updates and backup](#updates-and-backup)
- [Troubleshooting](#troubleshooting)
- [Build the image](#build-the-image)

## Requirements

- **Frigate 0.14 or later** (tested with 0.18), with go2rtc for the live view (included in Frigate).
- Spyglass must reach **Frigate's unauthenticated API port**, `5000`, not the authenticated port `8971`: Spyglass handles
  sign-in and rights itself. Never expose port 5000 to the Internet.
- Docker on amd64 or arm64.
- A few dozen MB of memory in normal use. The image is about 900 MB because of OpenCV and ffmpeg (blur editor).

## Unraid

**Easiest**: **Apps** tab, search for “Spyglass”, **Install**, then go to step 3. To install by hand:

1. Copy [`templates/spyglass.xml`](../templates/spyglass.xml) to `/boot/config/plugins/dockerMan/templates-user/`.
2. **Docker** → **Add Container** → choose the **Spyglass** template.
3. Fill in **FRIGATE_URL** (e.g. `http://192.168.0.2:5000`), **SPYGLASS_USER** and **SPYGLASS_PASSWORD** (the first
   administrator), the web port and the configuration folder.
4. **Apply**, then open `http://<server-ip>:8097`.
5. Once signed in, change the password in **Accounts → My password**, then **empty SPYGLASS_PASSWORD** in the template:
   it is only used to create the first account.

## Docker or Docker Compose

```sh
docker run -d --name spyglass -p 8097:80 \
  -v /path/to/spyglass:/config \
  -e FRIGATE_URL=http://192.168.0.2:5000 \
  -e SPYGLASS_USER=admin -e SPYGLASS_PASSWORD=change-me \
  --restart unless-stopped ghcr.io/bbtoff/spyglass:latest
```

```yaml
services:
  spyglass:
    image: ghcr.io/bbtoff/spyglass:latest
    container_name: spyglass
    restart: unless-stopped
    ports:
      - "8097:80"
    volumes:
      - ./spyglass:/config
    environment:
      FRIGATE_URL: http://frigate:5000      # name of the Frigate service if it is in the same file
      SPYGLASS_USER: admin
      SPYGLASS_PASSWORD: change-me          # remove after the first start
      TZ: Europe/London
```

## Variables

| Variable | Required | Role |
|---|---|---|
| `FRIGATE_URL` | yes | Address of the Frigate API, unauthenticated port: `http://192.168.0.2:5000` |
| `SPYGLASS_USER` / `SPYGLASS_PASSWORD` | no | Creates this administrator on start if it does not exist (the password is hashed at once). Empty it afterwards |
| `SPYGLASS_LANG` | no | Interface language: `auto` (the browser's, default), `en` or `fr`. The FR / EN button in the menu wins |
| `SPYGLASS_TITLE` | no | Name shown in the menu (default: Spyglass) |
| `SPYGLASS_AUTH` | no | `off` removes the sign-in page. **Only on a trusted network, never exposed** |
| `SPYGLASS_BLUR` | no | `off` turns the blur editor off |
| `TRUSTED_PROXIES` | no | Reverse proxies whose `X-Forwarded-For` header is trusted (default: private networks) |
| `TZ` | no | Time zone of the container, for notification times and the morning summary |
| `SPYGLASS_PUSH_CONTACT` | no | Contact given to the push services (`mailto:…` or `https://…`) |

The internal port is **80**. The only volume is **`/config`**.

## Accounts and rights

In **Accounts** (administrators):

- **Role**: *Administrator* (everything, manages the accounts) or *User*.
- **Features** of a user: Live, Events, Recordings, Explore, see exports, create / delete exports, System, control the
  cameras (PTZ, intercom).
- **Cameras**: all of them, or a selection.
- **Temporary access**: a link valid from 1 hour to 31 days, limited to Live, Events and Recordings and to the chosen
  cameras. *Revoke* stops it at once.
- **Sign-in log**: successes, failures and links opened, with the IP address and the device.

From the container console, if you are locked out:

```sh
spyglass-passwd admin                  # creates the account (administrator) or changes its password
spyglass-passwd mary --role user       # creates a user
spyglass-passwd --delete mary          # deletes the account
spyglass-passwd --list                 # lists the accounts
```

How accounts are protected: [SECURITY.md](../SECURITY.md).

## Phone notifications

Turn them on for each device in **Accounts → Notifications on this device**. A notification with the picture arrives when
Frigate reports something, and tapping it opens Spyglass. You can choose the cameras, alerts only or all detections, a time
range, away mode only, and a night summary every morning. An account only receives its own cameras.

- **HTTPS is required** (by the browsers).
- **iPhone / iPad** (iOS 16.4 or later): open Spyglass in Safari → *Share* → *Add to Home Screen*, then turn the
  notifications on from the Spyglass icon.
- The container must reach the Internet over HTTPS (Web Push, encrypted end to end).

## House: away / home (Home Assistant)

Set it in **System → Settings**, or let Home Assistant do it. In away mode, phones set to *only in away mode* receive
notifications, and kiosk screens switch to watch mode.

**System → Settings → Show the Home Assistant configuration** gives the block to paste in `configuration.yaml`:

```yaml
rest_command:
  spyglass_away:
    url: https://spyglass.example.com/hook/presence
    method: POST
    headers:
      Authorization: "Bearer <token>"
    content_type: application/json
    payload: '{"state": "away"}'
  spyglass_home:
    url: https://spyglass.example.com/hook/presence
    method: POST
    headers:
      Authorization: "Bearer <token>"
    content_type: application/json
    payload: '{"state": "home"}'
```

Then call `rest_command.spyglass_away` in an automation. *New token* invalidates the old one.

## Wall screen: kiosk link

In **Layout**, **Kiosk link** copies the address that opens the current view full screen, without menus:
`https://…/#live?view=Night&kiosk`. Add `&vigie` to start watch mode too. The screen stays on. To leave the kiosk on the
device, press and hold the top left corner for 2 seconds.

## Search by description

**Explore** can search in plain language (“white truck”) with Frigate's semantic search, to turn on in Frigate:

```yaml
semantic_search:
  enabled: True
  model_size: small
```

## PTZ, sound and intercom

- **PTZ** (ONVIF declared in Frigate): pad, zoom and saved positions in the full view, for accounts that may *control the cameras*.
- **Sound**: *Sound* button when the go2rtc stream has audio. One sound at a time.
- **Intercom**: *Talk* button on cameras with a speaker. Needs HTTPS and microphone access; from outside, go2rtc must be able
  to establish the WebRTC connection (`webrtc.candidates` in Frigate's go2rtc configuration).

## Blurring exports

**Exports → an export → Blur…** opens the editor: see [BLURRING.md](BLURRING.md). The CPU usage is set in **System → Settings**.
Blurred videos go to `/config/floutes`; beyond 50, the oldest are deleted. For accounts that can create exports and see every camera.

## Access from the Internet

Spyglass can sit behind an HTTPS reverse proxy (Nginx Proxy Manager, Traefik, Caddy…):

1. **HTTPS required**, with HSTS.
2. **WebSockets enabled** on the proxy (needed for the live view).
3. **`TRUSTED_PROXIES`** set to the proxy's address, so that Spyglass sees the visitors' real address.
4. *(Optional)* another authentication in front (Authelia, Authentik…). Exclude `/g/` (temporary links) and `/hook/presence`
   (Home Assistant), which have their own token.
5. **A brute-force filter** (CrowdSec, fail2ban) on the proxy logs: failed sign-ins are `POST /auth/login` answered with `401`.
   Example of a CrowdSec scenario:

   ```yaml
   type: leaky
   name: local/spyglass-bf
   description: "Repeated failed sign-ins on Spyglass"
   filter: "evt.Meta.http_verb == 'POST' && evt.Meta.http_path startsWith '/auth/login' && evt.Meta.http_status == '401'"
   groupby: evt.Meta.source_ip
   capacity: 5
   leakspeed: 1m
   blackhole: 5m
   labels:
     remediation: true
   ```
6. Never expose Frigate's port 5000.

## Files in /config

| File | Content |
|---|---|
| `users.conf` | Accounts and password hashes |
| `permissions.json` | Rights of the users |
| `.session-key` | Session signing key (deleting it signs everyone out) |
| `guests.json` | Temporary access |
| `journal.log` | Sign-in log |
| `camera-history.json` | Camera availability |
| `floutes/` | Blurred videos and editor data |
| `vigie/` | Layouts, notification subscriptions, house state |

(*Vigie* is the project's former name; the folder names were kept so that nothing is lost on update.)

## Updates and backup

- **Unraid**: Docker tab → *Check for updates* → *Apply update*.
- **Docker**: `docker pull ghcr.io/bbtoff/spyglass:latest`, then recreate the container.
- `:latest` is the last published version, rebuilt every week with the nginx security fixes. For a fixed version, use a number
  such as `:1.2.0`. `:dev` follows development: newer, but less tested.
- **Backup**: **System → Settings → Download a backup**. It contains password hashes and guest links: keep it private.

## Troubleshooting

| Symptom | Likely cause and fix |
|---|---|
| “Frigate unreachable” / no picture | Wrong `FRIGATE_URL`, or port 8971 instead of 5000. Test from the server: `curl http://<ip>:5000/api/version` |
| Live view black, snapshots work | H.265 stream the browser cannot play, or WebSockets blocked by the proxy. Switch to *Snapshots*, enable WebSockets, or use an H.264 stream |
| Live view stutters | Too many full resolution streams for the computer or the connection: tile menu → *Quality* to use the light `camera_sub` stream |
| “video unavailable · snapshots 1/s” on a tile | The video failed several times: the tile retries on its own (30 s, then up to 2 min) |
| Back to the sign-in page after signing in | Server clock off, or cookie blocked. Behind a proxy, check that it sends `X-Forwarded-Proto` |
| Every sign-in seems to come from the same address | `TRUSTED_PROXIES` does not contain the proxy's address |
| “Too many attempts” | 10 per minute and per address: wait a minute |
| Notifications cannot be turned on | HTTPS required; on iPhone, add Spyglass to the home screen first |
| No notification received | *Send a test*; check the settings and that the container reaches the Internet |
| *Talk* fails from outside | Set `webrtc.candidates` in Frigate's go2rtc configuration with your public address |
| Administrator password lost | Container console: `spyglass-passwd <name>` |

## Build the image

```sh
docker build -t spyglass:latest .
```

The French pages in `html/` are the source; `i18n/build.py` generates the English ones and stops the build if a translation is missing.
