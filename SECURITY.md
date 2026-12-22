# Security

## Reporting a problem

Please do not open a public issue for a vulnerability. Use **Security → Report a vulnerability** on this repository.
Only the latest version is supported.

## What Spyglass does

- **Allow-list**: only the Frigate API paths the interface needs are relayed. Even an administrator cannot change
  Frigate's configuration or restart it through Spyglass.
- **Per-camera rights** are checked by the server on every request; answers that list cameras are filtered, and never
  contain stream addresses or credentials for non-administrators.
- **Passwords**: PBKDF2-SHA256, 600,000 iterations, random salt. **Sessions**: signed cookie, HttpOnly, SameSite,
  Secure over HTTPS; changing a password closes the other sessions.
- **Sign-in attempts** are limited per address and overall. A failed attempt answers `401`, so CrowdSec or fail2ban can act on it.
- **Page**: only Spyglass's own scripts can run (Content-Security-Policy with hashes); requests from other sites are refused.
- **Image**: everything downloaded at build time is checked against a hash; the image is rebuilt every week to pick up fixes.
- These rules are tested before each release (`tests/security.py`).

## Known limits

- Frigate's port 5000 has no authentication: never expose it. Only Spyglass should reach it, on your local network.
- An account with the *Live* right on a camera with a speaker could, with a hand-made client, send sound to it: go2rtc uses
  the same channel for watching and talking. The interface only offers *Talk* to accounts that may control cameras.
- `SPYGLASS_AUTH=off` removes the sign-in page. Use it only on a trusted network.
- A settings backup contains password hashes, guest links and notification keys. Keep it private.
