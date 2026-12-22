<p align="center">
  <img src="html/icon-192.png" width="88" alt="">
</p>

<h1 align="center">Spyglass for Frigate</h1>

<p align="center">
  <b>A viewing interface for <a href="https://frigate.video">Frigate NVR</a></b><br>
  A camera grid that fills the screen, zoom inside the picture, phone notifications,
  a real mobile version, and accounts with per-feature and per-camera rights.
</p>

<p align="center">
  <a href="https://github.com/bbtoff/spyglass/actions/workflows/docker.yml"><img src="https://github.com/bbtoff/spyglass/actions/workflows/docker.yml/badge.svg" alt="Docker image"></a>
  <img src="https://img.shields.io/badge/Frigate-0.18-blue" alt="Frigate 0.18">
  <img src="https://img.shields.io/badge/Docker-amd64%20%7C%20arm64-2496ED?logo=docker&logoColor=white" alt="amd64 | arm64">
  <img src="https://img.shields.io/badge/Unraid-template-F15A2C" alt="Unraid">
</p>

<p align="center"><b>English</b> · <a href="README.fr.md">Français</a></p>

![Live view: the grid fills the whole screen, a virtual camera at the bottom right](docs/en/live.png)

## Why Spyglass?

Frigate's interface is complete, but built to configure and analyse. Spyglass is built to **watch**: a page that
stays open on a screen, an app on your phone, and access for family or a neighbour without handing them the keys
to Frigate.

It does not replace Frigate. It is a small container that serves the page and relays Frigate's API. There is nothing
to install in Frigate and nothing to change in its configuration. The interface is in **English and French**.

## What it does

### An interface that steps aside

- **Hide everything**: the button at the top right (or the **H** key) slides the panels off screen
- **Events panel**: the arrow (or the **E** key) tucks it away and the grid takes the room
- Each camera's bar appears on hover and leaves when the mouse stops moving

| Controls hidden | Events panel tucked away |
|---|---|
| ![Controls hidden](docs/en/bars-off.png) | ![Events panel tucked away](docs/en/feed-off.png) |

### A grid that fills the screen, or that you arrange yourself

- **Auto**: the cameras fill the screen, with no scrolling and **no black bars**. Each tile keeps the aspect ratio of
  its camera; the small leftover is absorbed by cropping the edges very slightly.
- **Free placement** (*Layout* button): drop a tile anywhere, resize it by any edge, on a 6 to 48 column grid, with templates
- **Views** (“All”, “Night”, “Outside”…) saved **with your account**, so you find them on every browser
- Double-click a tile to open it full size, **right-click or long-press** for its menu
- **Kiosk link** for a wall tablet or a TV: the view full screen, no menus, screen always on
- **Sound**, two-way **intercom**, and **PTZ** controls, per camera

A tile's menu sets each camera separately: live video or one snapshot per second, **quality** (full resolution, or the
light `camera_sub` go2rtc stream), picture-in-picture, and virtual cameras. A discreet overlay shows what you are
really watching (`1920×1080 · 20 fps · delay 0.4 s`).

![A tile's menu](docs/en/tile-menu.png)

### Virtual cameras

A crop of a camera, added to the grid **as its own camera**: the front door seen by the driveway camera, the mailbox,
the gate. Zoom in, choose *Create a virtual camera*, adjust it on the tile and confirm. It then behaves like any other
camera: alerts, full view, playback with the same crop.

![Framing a virtual camera](docs/en/vcam.png)

### Zoom without leaving the grid

Scroll or pinch to zoom inside a tile, drag to move around, double-click to go back. Picture-in-picture has its own zoom.

![Zoom inside a tile](docs/en/zoom.png)

### See what happened

**Under the grid**, the last 24 hours of every camera: hover the timeline and each tile shows its picture at that moment;
click and they all play together. Jumps of 10 s and 1 min, previous / next event, 1× to 16×, keyboard shortcuts.

![Replay under the grid](docs/en/grid-replay.png)

| Events | Playback |
|---|---|
| ![Events](docs/en/events.png) | ![Event playback](docs/en/event-play.png) |
| Alerts and detections of the day, reviewed or not; **Last night** sums up 9 pm to the morning | Previous / next event, clip download |

![Recordings](docs/en/recordings.png)

| Synced cameras | Search |
|---|---|
| ![Synced cameras](docs/en/sync.png) | ![Search by period](docs/en/explore.png) |
| Up to 4 cameras played back at the same moment | By date, by time of day, or by description: “white truck”, “person with a bag” (Frigate's semantic search) |

### Keep watch

- **Watch mode**: the views cycle by themselves and the screen stays on
- **Spotlight**: the camera that spots a person or a vehicle goes full size for a few seconds
- **Phone notifications** with the picture, per camera, per schedule, or only when the house is in **away mode**
  (driven by Home Assistant), and a **night summary** every morning
- **A page that runs for days**: if a camera's video drops, the tile shows snapshots and retries on its own

### Blur before sharing

The **blur editor** hides faces and plates in an export before you send it: draw an area, let it track the subject, or
start from automatic suggestions. Everything is computed in the container; the original is never changed.

![Blur editor](docs/en/editor.png)

How to use it: [docs/BLURRING.md](docs/BLURRING.md).

### On the phone

Tabs at the bottom, a one or two column grid, snapshots by default to save mobile data. It installs on the home screen like an app.

<p align="center"><img src="docs/en/mobile-duo.png" width="560" alt="Spyglass on a phone"></p>

### Accounts and rights

Each account has its allowed features and visible cameras. Rights are enforced **by the server**, not just hidden in the page.

- **Temporary access**: a link valid for a few hours or days, limited to some cameras, that you can revoke at any time
- **Sign-in log**, **camera availability** over 7 days, **backup** and restore of the settings

| Temporary access and log | Camera availability |
|---|---|
| ![Temporary access and log](docs/en/guests-journal.png) | ![Camera availability](docs/en/availability.png) |

| Accounts | System |
|---|---|
| ![Accounts](docs/en/accounts.png) | ![System](docs/en/system.png) |

## Install

```sh
docker run -d --name spyglass -p 8097:80 \
  -v /path/to/spyglass:/config \
  -e FRIGATE_URL=http://192.168.0.2:5000 \
  -e SPYGLASS_USER=admin -e SPYGLASS_PASSWORD=change-me \
  --restart unless-stopped ghcr.io/bbtoff/spyglass:latest
```

Then open `http://<server>:8097` and sign in. An Unraid template is provided.

**➜ Unraid, Docker Compose, configuration, access from the Internet, updates and troubleshooting:
[docs/INSTALLATION.md](docs/INSTALLATION.md)**

## Good to know

- Spyglass changes nothing in Frigate and records nothing: it shows what Frigate records.
- It is a personal project, developed with the help of Claude (Anthropic's AI). It is tested daily on one Unraid server
  with 9 cameras and Frigate 0.18; feedback from other setups is welcome in the
  [Issues](https://github.com/bbtoff/spyglass/issues) or, for Unraid, in the [forum support thread](https://forums.unraid.net/topic/201698-support-spyglass-for-frigate/).
- Before exposing it to the Internet, read [the recommendations](docs/INSTALLATION.md#access-from-the-internet) and
  [SECURITY.md](SECURITY.md).

## License

Spyglass is released under the [MIT license](LICENSE). Components of the Docker image keep their own: see [docs/CREDITS.md](docs/CREDITS.md).

<sub>Spyglass is not affiliated with the Frigate project; “Frigate” is a trademark of Frigate, Inc. The camera pictures in the
screenshots are free photos from [Pexels](https://www.pexels.com/license/) (see [docs/CREDITS.md](docs/CREDITS.md)), edited to look like security cameras.</sub>
