# Free Dumb Games

Playable browser games by Joshua B. Clopper — single-file HTML games,
live at https://free-dumb-games.vercel.app/

The hub and every game here is an installable PWA: open the hub (or any
game) on a phone and use the install button / Add to Home Screen to
download it as an app. Played games work offline.

- **Swamp Strike 3D** (`swamp-strike/`) — Brotato-style airboat swamp shooter in 3D
- **Bayou Drift // Neon Airboat Assault** (`bayou-drift/`) — neon hover-fan swamp boat, no brakes, only the fan
- **HYDROMOTO // Swamp Runner** (`swamp-runner/`) — futuristic airboat arcade, quest runs
- **Summer Games 2026** (`summer-games/`) — hacky sack + skateboard Trick School
- **Hacky Sack Hero 3D** (`hacky-sack-3d/`) — 13 modes including Sack Pinball on a huge tilted table
- **Slang dat Thang** (`slang-dat-thang/`) — 3D swipe-throwing
- **Fingerboard Hybrid** (`fingerboard/`) — landscape fingerboard sim
- **Crawfish Protocol** (`crawfish-protocol/`)
- **Swamp Dawg Catacombs** (`catacombs/`)
- **SOULBOUND x Swamp Dawg** (`soulbound/`)
- **Swamp Dawg — 43 Stops** (`43-stops/`)

Also live: [Hacky Sack Hero](https://hacky-sack-hero.vercel.app) · [Swamp Dawg 3D](https://swamp-dawg-3d.vercel.app)

PWA files (manifest, icons, service worker, install button) are generated
by `tools/pwa-inject.py` — see `tools/PWA-README.md`. The icon PNGs are
regenerated in-repo by the `generate-pwa-icons` GitHub Actions workflow.
Pushes to `main` auto-deploy to Vercel.
