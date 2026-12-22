First public version of Spyglass for Frigate, a viewing interface for Frigate NVR. Older 1.x tags were private development versions.

## New
- Interface in English and French. It follows the browser; `SPYGLASS_LANG` or the button in the side bar changes it.
- Auto layout: tiles resize to fill the screen without black bars.
- Virtual cameras: crop part of a camera and add it to the grid as its own tile.
- The events panel can be hidden, and tile bars hide on their own.
- Documentation in English and French.

## Security
Please update if you run an earlier version.
- An account limited to some cameras could read events from the others with a crafted request.
- Event snapshots and clips are now checked per camera.
- With `SPYGLASS_AUTH=off`, only the calls the interface needs go through to Frigate. Restart and configuration are refused.
- Internal camera addresses are no longer sent to the browser.
- Notifications go to public HTTPS services only.
- Scripts are locked by hash (CSP), passwords use a stronger hash, and the login limit is global.
- nginx 1.30, with the December 2026 security fixes.

## Fixed
- Accounts with a dot in their name could not stay signed in.
- A settings backup could not be restored in some cases.
- Failed logins now answer 401, so the documented CrowdSec filter works.

## Install
`docker pull ghcr.io/bbtoff/spyglass:1.2.0`

See the README for setup. Spyglass is an independent project, not affiliated with Frigate.
