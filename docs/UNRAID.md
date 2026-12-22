# Spyglass for Frigate

A light web interface made for **watching** the cameras of your Frigate NVR. Frigate keeps recording and detecting; Spyglass only displays, and changes nothing in your Frigate setup.

![Live view](https://raw.githubusercontent.com/bbtoff/spyglass/main/docs/en/live.png)

## What it does

- **Live grid** that fills the screen, with zoom in every tile
- **Virtual cameras**: crop part of a camera and use it as its own tile
- **Synced playback**: all cameras at the same moment
- **Phone notifications**, per camera and per schedule (HTTPS needed)
- **Face and plate blurring** before you share a video
- **Accounts** limited to some cameras, and temporary guest links
- **English and French**, on desktop, tablet and phone

![Synced playback](https://raw.githubusercontent.com/bbtoff/spyglass/main/docs/en/sync.png)

![On a phone](https://raw.githubusercontent.com/bbtoff/spyglass/main/docs/en/mobile-duo.png)

## Before you start

You need a running Frigate server that Unraid can reach on **port 5000**. Tested with Frigate 0.18.

## Install

1. Click **Install** in the Apps tab.
2. **FRIGATE_URL**: the address of Frigate, for example http://192.168.1.10:5000
3. **SPYGLASS_USER** and **SPYGLASS_PASSWORD**: your first administrator account.
4. Click **Apply**, then open http://your-server:8097
5. Change your password in **Accounts**, then empty **SPYGLASS_PASSWORD** in the template. It is only used on the first start.

To reach Spyglass from the Internet, use HTTPS and read the [security advice](https://github.com/bbtoff/spyglass/blob/main/docs/INSTALLATION.md#access-from-the-internet) first. Never expose Frigate's port 5000.

## Help

- [Full guide](https://github.com/bbtoff/spyglass/blob/main/docs/INSTALLATION.md), also [in French](https://github.com/bbtoff/spyglass/blob/main/docs/INSTALLATION.fr.md)
- [Questions, bugs and ideas](https://github.com/bbtoff/spyglass/issues)

Free and open source (MIT). A personal project, developed with the help of AI, not affiliated with the Frigate project.
