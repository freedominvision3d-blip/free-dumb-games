# Free Dumb Games — PWA (installable apps)

Every game, plus the hub itself, is its own installable PWA. A player can
install **Free Dumb Games** (the whole arcade) or install any single game
straight to their home screen, and each one plays offline after its first
visit.

## What's in each folder

| File | What it is |
|---|---|
| `manifest.webmanifest` | App name, icons, orientation, theme — makes it installable |
| `icon-192.png`, `icon-512.png` | Home-screen icons (`purpose: any`) |
| `icon-maskable-512.png` | Android adaptive icon (art inside the 80% safe zone) |
| `sw.js` | Service worker scoped to that folder — offline cache |
| `index.html` | The game, plus two marked injection blocks (see below) |

The hub (tree root) has the same set; its icons are center-cropped from
`bg.jpg`. Game icons are generated programmatically (initials + title,
saturated colors on dark). Swamp Dawg 3D's standalone site
(`~/workspace/games/swamp-dawg-3d/site/`) got the same treatment.
Hacky Sack Hero's standalone site was left alone (it already had a PWA).

## The tool

`tools/pwa-inject.py` generates/regenerates everything and injects into
`index.html` between marker comments:

```
<!-- FDG-PWA:HEAD:START --> ... <!-- FDG-PWA:HEAD:END -->   (manifest link, theme-color, apple-touch-icon)
<!-- FDG-PWA:BODY:START --> ... <!-- FDG-PWA:BODY:END -->   (install pill + SW registration)
```

It is **idempotent**: re-running replaces the marked blocks, never duplicates
them, and never touches the `/_vercel/insights/script.js` analytics tag.

```bash
cd ~/workspace/games/freedom-vision-games
python3 tools/pwa-inject.py list              # all targets
python3 tools/pwa-inject.py all               # hub + 10 games + swamp-dawg standalone
python3 tools/pwa-inject.py crawfish-protocol # one game
python3 tools/pwa-inject.py hacky-sack-3d     # hacky-sack-3d ONLY (see below)
```

**`all` deliberately excludes `hacky-sack-3d`** — v8 was being built in
parallel when this landed, so the folder was not touched. Once v8 is copied
into `hacky-sack-3d/`, run the one command above and it gets the full PWA
treatment (manifest "Hacky Sack Hero 3D", icons, `fdg-hacky-sack-3d-v1`
cache, install pill).

## After updating a game

Just replace the game's `index.html` as usual, then re-run the injector for
that game to restore the PWA blocks (a fresh build won't have them):

```bash
python3 tools/pwa-inject.py <game-slug>
```

You do **not** need to bump the cache version for a normal game update —
HTML is network-first (below), so installed players get the new build on
their next online visit automatically.

## Cache versioning / update strategy

- Cache names are versioned: `fdg-hub-v1`, `fdg-<game>-v1`, …
- **HTML: network-first**, cache fallback. Online players always get the
  newest build; offline players get the last cached one. No stale-forever.
- **Static assets** (icons, bg.jpg, manifest): stale-while-revalidate.
- `skipWaiting()` + `clients.claim()`: a new service worker takes over
  immediately instead of waiting for all tabs to close.
- On activate, a worker deletes only **its own** older cache versions
  (`fdg-<slug>-v*`) — never another game's cache.
- Bump the version only when you want to force every old cache out
  (e.g. a bad cache shipped): `python3 tools/pwa-inject.py all --version 2`.
  Note this rewrites every `sw.js`; browsers pick it up on next visit.

## Offline behavior

- **Hub**: precaches only its shell (`index.html`, `bg.jpg`, manifest,
  icons) — it does **not** precache all 11 games (too heavy). Games are
  cached as they're visited, so anything played once works offline after.
- **Each game**: its own service worker (folder scope) precaches its
  `index.html` + manifest + icons on first visit. The game's worker wins
  over the hub's for its folder, so they don't fight.
- `/_vercel/` analytics requests are never cached; cross-origin requests
  (the two external game cards) are network-only.

## Install UX

- Chrome/Android: the browser's `beforeinstallprompt` is captured and an
  "Install app" pill appears bottom-right (above the safe area, dismissible
  with × — dismissal is remembered for the session). Tapping it fires the
  real install prompt; the pill hides after install/accept.
- iOS Safari (no `beforeinstallprompt`): the pill shows and tapping it
  displays "Share → Add to Home Screen" instructions.
- Already installed (standalone display mode): the pill never shows.

## Orientations

Fingerboard and Soulbound (side-scroller, 960×600 canvas) are `landscape`;
everything else, including the hub, is `portrait`. Change in the `TARGETS`
table at the top of `tools/pwa-inject.py`, then re-run.

## Deploy note

Nothing here deploys itself. The PWA files ride along with the normal
hub deploy (GitHub → Vercel); service workers require HTTPS, which Vercel
provides. Swamp Dawg 3D's standalone files deploy with that site.
