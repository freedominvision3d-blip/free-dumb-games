#!/usr/bin/env python3
"""
Free Dumb Games — PWA injector (idempotent).

Gives the hub and each game its own installable PWA: manifest.webmanifest,
icon-192.png / icon-512.png / icon-maskable-512.png, sw.js, plus a marked
injection block in index.html (manifest link + theme-color + apple-touch-icon
in <head>; install pill + service-worker registration before </body>).

Re-running REPLACES the marked blocks — it never duplicates tags or buttons:
    <!-- FDG-PWA:HEAD:START --> ... <!-- FDG-PWA:HEAD:END -->
    <!-- FDG-PWA:BODY:START --> ... <!-- FDG-PWA:BODY:END -->

Usage:
    python3 tools/pwa-inject.py all                 # hub + 10 games + swamp-dawg standalone
    python3 tools/pwa-inject.py hub                 # just the hub
    python3 tools/pwa-inject.py crawfish-protocol   # just one game
    python3 tools/pwa-inject.py hacky-sack-3d       # AFTER the v8 build is copied in
    python3 tools/pwa-inject.py swamp-dawg-3d-standalone
    python3 tools/pwa-inject.py all --version 2     # bump cache version everywhere
    python3 tools/pwa-inject.py list

NOTE: `all` deliberately EXCLUDES hacky-sack-3d (v8 was being built in
parallel when this landed). Run it explicitly once v8 is in place.

Cache strategy (see tools/PWA-README.md): versioned cache names
(fdg-<slug>-v<N>), HTML network-first with cache fallback (updates land on
the next online visit, offline still works), static assets
stale-while-revalidate, skipWaiting + clients.claim, old caches deleted on
activate. The hub precaches only its shell; games precache only themselves.
"""
import argparse
import base64
import glob
import json
import os
import re
import sys

TREE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SWAMP_DAWG_SITE = os.path.expanduser("~/workspace/games/swamp-dawg-3d/site")
FONT_BOLD = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"

# slug -> config. dir is relative to TREE unless absolute.
# colors: (background top, background bottom, accent, accent2) — sharp, dark, no pastels.
TARGETS = {
    "hub": dict(
        dir=".", name="Free Dumb Games", short_name="Free Dumb Games",
        description="Bayou-built free games. Play in your browser or install the whole arcade.",
        orientation="portrait", theme="#04120c", background="#04120c",
        # version=6: Dec 29, 2026 Fingerboard Treadmill 3.1 swap staged —
        # version=5: Dec 28, 2026 Gyro Labyrinth v2.1 swap (daily/marbles/stars) —
        # force installed hub PWAs to drop the v3 cache. Baked into the
        # target (not just --version) so the GitHub workflow, which runs
        # slugs with no --version, keeps the bump.
        cache="fdg-hub", version=11,
        precache=["index.html", "assets/hub-bg.jpg", "manifest.webmanifest",
                  "icon-192.png", "icon-512.png", "icon-maskable-512.png"],
        icon_from="bg.jpg", hub=True,
    ),
    "swamp-strike": dict(
        dir="swamp-strike", name="Swamp Strike 3D", short_name="Swamp Strike",
        description="3D airboat shooter. Always moving, guns fire themselves — and kick you back.",
        orientation="portrait", theme="#031014", background="#031014",
        cache="fdg-swamp-strike", initials="SS", lines=["SWAMP", "STRIKE"],
        colors=("#03141c", "#010608", "#39ffb0", "#37e2ff"),
    ),
    "bayou-drift": dict(
        dir="bayou-drift", name="Bayou Drift", short_name="Bayou Drift",
        description="Bayou Patrol vs Poacher Raiders. Drift the fan boat, hold fire, run Cameron to New Orleans.",
        orientation="portrait", theme="#03150f", background="#000000",
        cache="fdg-bayou-drift", initials="BD", lines=["BAYOU", "DRIFT"],
        colors=("#0a0218", "#000000", "#00fff2", "#ff2bd6"),
    ),
    "swamp-runner": dict(
        dir="swamp-runner", name="HYDROMOTO // Swamp Runner", short_name="Swamp Runner",
        description="Futuristic airboat arcade. Fire your cannon, mind the recoil, run quests.",
        orientation="portrait", theme="#040c0a", background="#040c0a",
        cache="fdg-swamp-runner", initials="HR", lines=["HYDROMOTO", "SWAMP RUNNER"],
        colors=("#0e3128", "#040c0a", "#b6ff4d", "#2ff5d0"),
    ),
    "summer-games": dict(
        dir="summer-games", name="Summer Games 2026", short_name="Summer Games",
        description="Hacky sack + trick school. Juggle the sack, land skateboard tricks, stack coins.",
        orientation="portrait", theme="#0a1330", background="#0a1330",
        cache="fdg-summer-games", initials="SG", lines=["SUMMER", "GAMES 2026"],
        colors=("#12245e", "#050a1e", "#ffb300", "#00c8ff"),
    ),
    "slang-dat-thang": dict(
        dir="slang-dat-thang", name="Slang dat Thang", short_name="Slang dat Thang",
        description="3D swipe-throwing: tee-off, javelin, Jenga tower, frisbee golf. Power is all in the swipe.",
        orientation="portrait", theme="#0a140f", background="#0a140f",
        cache="fdg-slang-dat-thang", initials="SDT", lines=["SLANG", "DAT THANG"],
        colors=("#123524", "#050d08", "#ffb300", "#39ff88"),
    ),
    # Dec 29, 2026: Treadmill 3.1 swap staged over v4 Hybrid (Joshua go pending);
    # version=2 forces installed PWAs to drop the v4 cache.
    "fingerboard": dict(
        dir="fingerboard", name="Fingerboard Sim", short_name="Fingerboard",
        description="Merged two-finger fingerboard: vert quarter pipe, goals, replay, daily lines, lessons, paint shop. Turn your phone sideways.",
        orientation="landscape", theme="#1b1d22", background="#1b1d22",
        cache="fdg-fingerboard", version=3, initials="FB", lines=["FINGER", "BOARD"],
        colors=("#2a1a08", "#0d0a06", "#ffb020", "#ff5a2a"),
    ),
    # Dec 28, 2026: swapped to v3.5.2 (movement/sprite fixes, Operator B
    # dropped, boss re-skinned); version=2 forces installed PWAs to drop
    # the v3.4.1 cache. Baked in so the GitHub workflow (no --version)
    # keeps the bump.
    "crawfish-protocol": dict(
        dir="crawfish-protocol", name="Swamp Dawg: The Crawfish Protocol", short_name="Crawfish Protocol",
        description="Top-down swamp survival across 15 chapters, Cameron to New Orleans. v3.5.2 movement and sprite rebuild.",
        orientation="portrait", theme="#0a0d0a", background="#0a0d0a",
        cache="fdg-crawfish-protocol", version=2, initials="CP", lines=["CRAWFISH", "PROTOCOL"],
        colors=("#2e0a06", "#0d0503", "#ff3b1f", "#ffb300"),
    ),
    "catacombs": dict(
        dir="catacombs", name="Swamp Dawg Catacombs 3D", short_name="Catacombs 3D",
        description="43-stop 3D dungeon campaign, Lafayette to Jackson Square. Gather, craft, survive the dark.",
        orientation="portrait", theme="#0a0d0a", background="#0a0d0a",
        cache="fdg-catacombs", initials="SC", lines=["SWAMP DAWG", "CATACOMBS"],
        colors=("#160a24", "#05030c", "#9d4dff", "#39ff88"),
    ),
    "soulbound": dict(
        dir="soulbound", name="SOULBOUND x Swamp Dawg", short_name="SOULBOUND",
        description="Side-scrolling story: sever amber chains, never people. Contraband Bayou.",
        orientation="landscape", theme="#05080a", background="#05080a",
        cache="fdg-soulbound", initials="SB", lines=["SOUL", "BOUND"],
        colors=("#1c1206", "#05080a", "#ffb300", "#ff3e6c"),
    ),
    "43-stops": dict(
        dir="43-stops", name="Swamp Dawg — 43 Stops", short_name="43 Stops",
        description="The original Swamp Dawg: 43 stops through the bayou.",
        orientation="portrait", theme="#0a0d0a", background="#0a0d0a",
        cache="fdg-43-stops", initials="43", lines=["SWAMP DAWG", "43 STOPS"],
        colors=("#0c2412", "#040a05", "#39ff88", "#ffb300"),
    ),
    # Built in parallel as v8 — run explicitly AFTER v8 is copied into the tree.
    "hacky-sack-3d": dict(
        dir="hacky-sack-3d", name="Hacky Sack Hero 3D", short_name="Hacky Sack 3D",
        description="The full game in real 3D — creator, shop, 13 modes incl. Sack Pinball, 8 worlds, true tumble physics.",
        orientation="portrait", theme="#0a0a0a", background="#0a0a0a",
        cache="fdg-hacky-sack-3d", initials="HS", lines=["HACKY SACK", "HERO 3D"],
        colors=("#1a0f2e", "#07040f", "#f093fb", "#4facfe"),
    ),
    # Added Dec 22, 2026 — Joshua's canvas-engine v2, replaces pulled cards.
    # Dec 29, 2026: v2.1 era/time-loop swap staged; version=3 forces
    # Dec 27, 2026: swapped to the 3D rebuild (v2.0); version=2 forces
    # installed PWAs to drop the old 2D cache. Baked in so the GitHub
    # workflow (no --version) keeps the bump.
    "swamp-dawg-survival": dict(
        dir="swamp-dawg-survival", name="Swamp Dawg: Louisiana Survival",
        short_name="Swamp Dawg",
        description="Now in 3D: 43 levels from Cameron to New Orleans. Aliens, zombies, gris-gris — survive the bayou.",
        orientation="portrait", theme="#04120c", background="#04120c",
        cache="fdg-swamp-dawg-survival", version=3, initials="SD", lines=["SWAMP DAWG", "SURVIVAL"],
        colors=("#0c2a16", "#030a05", "#ffb300", "#39ff88"),
    ),
    # Added Dec 26, 2026 — batch two (v1.1 fix passes), hub redesign launch.
    "gyro-labyrinth": dict(
        dir="gyro-labyrinth", name="Gyro Labyrinth 3D", short_name="Gyro Labyrinth",
        description="Tilt/gyro marble labyrinth: 28 levels, daily maze, marble shop, stars. The Hunter is on your tail.",
        orientation="portrait", theme="#04140a", background="#04140a",
        cache="fdg-gyro-labyrinth", version=2, initials="GL", lines=["GYRO", "LABYRINTH"],
        colors=("#0a2e14", "#020a04", "#76ff03", "#00e5ff"),
    ),
    "pyramid-chess": dict(
        dir="pyramid-chess", name="Pyramid Chess", short_name="Pyramid Chess",
        description="Chess on a stepped pyramid with a card deck. Contraband Bayou rules apply.",
        orientation="portrait", theme="#140e02", background="#140e02",
        cache="fdg-pyramid-chess", initials="PC", lines=["PYRAMID", "CHESS"],
        colors=("#2e2004", "#0a0601", "#ffd23f", "#ff6b1a"),
    ),
    "sacred-deck": dict(
        dir="sacred-deck", name="Sacred Deck", short_name="Sacred Deck",
        description="Sacred-geometry roguelite: Platonic solids, a card board, runs that persist.",
        orientation="portrait", theme="#12041e", background="#12041e",
        cache="fdg-sacred-deck", initials="SD", lines=["SACRED", "DECK"],
        colors=("#24083e", "#070110", "#e040fb", "#ffd23f"),
    ),
    "soulbound-3d": dict(
        dir="soulbound-3d", name="Swamp Dawg × SOULBOUND 3D", short_name="SOULBOUND 3D",
        description="Five chapters in 3D. Bind souls, release souls — never sever people.",
        orientation="portrait", theme="#14040a", background="#14040a",
        cache="fdg-soulbound-3d", initials="SB3", lines=["SOULBOUND", "3D"],
        colors=("#2e0a14", "#0a0205", "#ff3e6c", "#ffb300"),
    ),
    # Added Dec 28, 2026 — King of the Hill v1.1, 17th hub card.
    "king-of-the-hill": dict(
        dir="king-of-the-hill", name="King of the Hill", short_name="King of the Hill",
        description="3D chess on a 12x12 stepped mountain. Deck of Fate cards, piece specials — checkmate, or a safe king on the gold summit.",
        orientation="portrait", theme="#050914", background="#050914",
        cache="fdg-king-of-the-hill", initials="KH", lines=["KING OF", "THE HILL"],
        colors=("#101a3a", "#050914", "#f0a832", "#7ea6ff"),
    ),
    # Added Dec 28, 2026 — FlickyBall v1.1, 18th hub card.
    # Dec 29, 2026: v2.1 kick-zone swap staged; version=2 forces installed
    # PWAs to drop the v1.1 cache.
    "flicky-ball": dict(
        dir="flicky-ball", name="FlickyBall", short_name="FlickyBall",
        description="Football x pinball, no flippers, just your boot. Only the kick zone is yours — clutch saves, spring pads, pit cannons.",
        orientation="portrait", theme="#050a08", background="#050a08",
        cache="fdg-flicky-ball", version=2, initials="FB", lines=["FLICKY", "BALL"],
        colors=("#0a2412", "#020805", "#b6ff2e", "#00e5ff"),
    ),
    # Added Jan 1, 2027 — Hacky Sack Hero VR (WebXR, standing), 19th hub card.
    "hacky-sack-vr": dict(
        dir="hacky-sack-vr", name="Hacky Sack Hero VR", short_name="Hacky VR",
        description="FOOT-FIRST standing WebXR: 13 Hacky Sack Hero modes + FlickyBall. Look down, hands behind back; ankle controllers, low-blob or gaze+shift kicks.",
        orientation="portrait", theme="#04120c", background="#04120c",
        cache="fdg-hacky-sack-vr", version=3, initials="VR", lines=["HACKY SACK", "HERO VR"],
        colors=("#0a2412", "#020805", "#39ff88", "#ff2bd6"),
    ),
    "swamp-dawg-3d-standalone": dict(
        dir=SWAMP_DAWG_SITE, name="Swamp Dawg 3D", short_name="Swamp Dawg 3D",
        description="3D base defense: build by day on the bayou, defend by night. Hold the camp.",
        orientation="portrait", theme="#0a140f", background="#0a140f",
        cache="fdg-swamp-dawg-3d", initials="SD", lines=["SWAMP", "DAWG 3D"],
        colors=("#0c2a16", "#030a05", "#39ff88", "#ffb300"),
    ),
}
ALL_EXCLUDES = {"hacky-sack-3d"}  # see module docstring

# The GitHub workflow (.github/workflows/generate-pwa-icons.yml) runs an
# explicit slug list, and the Muse GitHub connector cannot edit workflow
# files (no Workflows permission — it was committed via Joshua's Chrome).
# So games added after the workflow was written ride along with a listed
# slug: running "hub" also generates these targets' icons/manifest/sw.
ALSO_RUN = {"hub": ["fingerboard", "swamp-dawg-survival", "gyro-labyrinth", "pyramid-chess",
                    "sacred-deck", "soulbound-3d", "king-of-the-hill", "flicky-ball", "hacky-sack-vr"]}


def decode_b64_assets():
    """Binary images (hub key art, card screenshots) can't be pushed through
    the text-only GitHub connector, so they land in the repo as .b64 text
    under assets/ and this step materializes them in-repo when the workflow
    runs the injector. Idempotent: decodes every assets/**/*.b64 to the same
    path without the .b64 suffix, overwriting. The .b64 files stay in place."""
    assets = os.path.join(TREE, "assets")
    for src in sorted(glob.glob(os.path.join(assets, "**", "*.b64"), recursive=True)):
        dst = src[:-len(".b64")]
        if os.path.commonpath([assets, dst]) != assets:
            raise SystemExit("ERROR: refusing to decode outside assets/: %s" % src)
        with open(src, "rb") as f:
            data = base64.b64decode(f.read(), validate=False)
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        with open(dst, "wb") as f:
            f.write(data)
        print("decoded %s -> %s (%d bytes)" % (os.path.relpath(src, TREE),
                                              os.path.relpath(dst, TREE), len(data)))


# ---------------------------------------------------------------- icons
def _hex(c):
    c = c.lstrip("#")
    return tuple(int(c[i:i + 2], 16) for i in (0, 2, 4))


def _fit_font(draw, text, max_w, start):
    from PIL import ImageFont
    size = start
    while size > 10:
        f = ImageFont.truetype(FONT_BOLD, size)
        if draw.textlength(text, font=f) <= max_w:
            return f
        size -= 6
    return ImageFont.truetype(FONT_BOLD, 10)


def game_icon(cfg, size, maskable):
    """Distinct branded icon: dark gradient, bold initials, title lines, accent bars.
    Maskable variant keeps all content inside the center 80% safe zone."""
    from PIL import Image, ImageDraw
    S = 512
    top, bottom, accent, accent2 = [_hex(c) for c in cfg["colors"]]
    img = Image.new("RGB", (S, S))
    d = ImageDraw.Draw(img)
    for y in range(S):
        t = y / (S - 1)
        d.line([(0, y), (S, y)], fill=tuple(int(top[i] + (bottom[i] - top[i]) * t) for i in range(3)))
    # diagonal accent slash, top-right (clipped by mask on maskable — fine, it's bleed art)
    d.polygon([(S * 0.62, 0), (S, 0), (S, S * 0.38)], fill=accent2)
    d.polygon([(0, S), (0, S * 0.80), (S * 0.20, S)], fill=accent)
    pad = S * 0.10 if maskable else S * 0.06   # safe-zone padding
    box_w = S - 2 * pad
    # accent frame inside safe zone
    d.rectangle([pad, pad, S - pad, S - pad], outline=accent, width=10)
    # initials, big and centered upper
    f_init = _fit_font(d, cfg["initials"], box_w * 0.82, 300)
    bbox = d.textbbox((0, 0), cfg["initials"], font=f_init)
    iw, ih = bbox[2] - bbox[0], bbox[3] - bbox[1]
    ix, iy = (S - iw) / 2 - bbox[0], S * 0.16 - bbox[1]
    d.text((ix + 7, iy + 7), cfg["initials"], font=f_init, fill=(0, 0, 0))
    d.text((ix, iy), cfg["initials"], font=f_init, fill=accent)
    # divider bar
    bar_y = S * 0.16 + ih + S * 0.055
    d.rectangle([S * 0.30, bar_y, S * 0.70, bar_y + 10], fill=accent2)
    # title lines
    y = bar_y + S * 0.045
    for line in cfg["lines"]:
        f = _fit_font(d, line, box_w * 0.86, 64)
        w = d.textlength(line, font=f)
        bb = d.textbbox((0, 0), line, font=f)
        d.text(((S - w) / 2, y - bb[1]), line, font=f, fill=(255, 255, 255))
        y += (bb[3] - bb[1]) + S * 0.028
    if size != S:
        img = img.resize((size, size), Image.LANCZOS)
    return img


def hub_icon(cfg, folder, size, maskable):
    """Hub icon derived from Joshua's bg.jpg artwork: center crop; maskable
    variant shrinks art into the 80% safe zone on the hub background color."""
    from PIL import Image
    art = Image.open(os.path.join(folder, cfg["icon_from"])).convert("RGB")
    w, h = art.size
    side = min(w, h)
    art = art.crop(((w - side) // 2, (h - side) // 2, (w + side) // 2, (h + side) // 2))
    if not maskable:
        return art.resize((size, size), Image.LANCZOS)
    canvas = Image.new("RGB", (512, 512), _hex(cfg["background"]))
    inner = int(512 * 0.80)
    canvas.paste(art.resize((inner, inner), Image.LANCZOS), ((512 - inner) // 2, (512 - inner) // 2))
    return canvas.resize((size, size), Image.LANCZOS) if size != 512 else canvas


def write_icons(cfg, folder):
    make = (lambda size, mask: hub_icon(cfg, folder, size, mask)) if cfg.get("icon_from") \
        else (lambda size, mask: game_icon(cfg, size, mask))
    for name, size, mask in [("icon-192.png", 192, False), ("icon-512.png", 512, False),
                             ("icon-maskable-512.png", 512, True)]:
        img = make(size, mask)
        if cfg.get("icon_from"):
            # photographic art: 256-color palette keeps precache weight sane
            img = img.quantize(colors=256, method=2)
        img.save(os.path.join(folder, name), optimize=True)


# ---------------------------------------------------------------- manifest / sw
def write_manifest(cfg, folder):
    manifest = {
        "name": cfg["name"],
        "short_name": cfg["short_name"],
        "description": cfg["description"],
        "start_url": ".",
        "scope": ".",
        "display": "standalone",
        "orientation": cfg["orientation"],
        "theme_color": cfg["theme"],
        "background_color": cfg["background"],
        "icons": [
            {"src": "icon-192.png", "sizes": "192x192", "type": "image/png", "purpose": "any"},
            {"src": "icon-512.png", "sizes": "512x512", "type": "image/png", "purpose": "any"},
            {"src": "icon-maskable-512.png", "sizes": "512x512", "type": "image/png", "purpose": "maskable"},
        ],
    }
    with open(os.path.join(folder, "manifest.webmanifest"), "w") as f:
        json.dump(manifest, f, indent=2)
        f.write("\n")


SW_TEMPLATE = """/* Free Dumb Games service worker — __CACHE__ (generated by tools/pwa-inject.py; do not hand-edit, re-run the injector). */
'use strict';
var CACHE = '__CACHE__';
var PRECACHE = __PRECACHE__;

self.addEventListener('install', function (e) {
  e.waitUntil(
    caches.open(CACHE)
      .then(function (c) { return c.addAll(PRECACHE); })
      .then(function () { return self.skipWaiting(); })
  );
});

self.addEventListener('activate', function (e) {
  e.waitUntil(
    caches.keys().then(function (keys) {
      return Promise.all(keys.map(function (k) {
        // Only clean OUR OWN old versions — never another game's cache.
        if (k.indexOf('__PREFIX__-v') === 0 && k !== CACHE) return caches.delete(k);
      }));
    }).then(function () { return self.clients.claim(); })
  );
});

self.addEventListener('fetch', function (e) {
  var req = e.request;
  if (req.method !== 'GET') return;
  var url = new URL(req.url);
  if (url.origin !== self.location.origin) return;          // external: network only
  if (url.pathname.indexOf('/_vercel/') === 0) return;      // analytics: never cache

  var isHTML = req.mode === 'navigate' ||
    (req.headers.get('accept') || '').indexOf('text/html') !== -1;

  if (isHTML) {
    // Network-first: updates land on the next online visit; cache is the
    // offline fallback. Navigations fall back to this scope's index.html.
    e.respondWith(
      fetch(req).then(function (res) {
        var copy = res.clone();
        caches.open(CACHE).then(function (c) { c.put(req, copy); });
        return res;
      }).catch(function () {
        return caches.match(req, { ignoreSearch: true }).then(function (hit) {
          return hit || caches.match('index.html');
        });
      })
    );
    return;
  }

  // Static assets: stale-while-revalidate.
  e.respondWith(
    caches.match(req).then(function (hit) {
      var net = fetch(req).then(function (res) {
        if (res && res.status === 200) {
          var copy = res.clone();
          caches.open(CACHE).then(function (c) { c.put(req, copy); });
        }
        return res;
      }).catch(function () { return hit; });
      return hit || net;
    })
  );
});
"""


def write_sw(cfg, folder, version):
    precache = cfg.get("precache") or ["index.html", "manifest.webmanifest",
                                       "icon-192.png", "icon-512.png", "icon-maskable-512.png"]
    sw = (SW_TEMPLATE
          .replace("__CACHE__", "%s-v%d" % (cfg["cache"], version))
          .replace("__PREFIX__", cfg["cache"])
          .replace("__PRECACHE__", json.dumps(precache)))
    with open(os.path.join(folder, "sw.js"), "w") as f:
        f.write(sw)


# ---------------------------------------------------------------- injection
HEAD_BLOCK = """<!-- FDG-PWA:HEAD:START -->
<link rel="manifest" href="manifest.webmanifest">
<meta name="theme-color" content="__THEME__">
<link rel="apple-touch-icon" href="icon-192.png">
<meta name="mobile-web-app-capable" content="yes">
<meta name="apple-mobile-web-app-capable" content="yes">
<meta name="apple-mobile-web-app-status-bar-style" content="black-translucent">
<meta name="apple-mobile-web-app-title" content="__SHORT__">
<!-- FDG-PWA:HEAD:END -->"""

BODY_BLOCK = """<!-- FDG-PWA:BODY:START -->
<div id="fdg-install" hidden>
  <button id="fdg-install-btn" type="button">__LABEL__</button>
  <button id="fdg-install-x" type="button" aria-label="Dismiss install prompt">&times;</button>
</div>
<div id="fdg-install-ios" hidden>To install: tap <b>Share</b> &#8599; then <b>Add to Home Screen</b>.
  <button id="fdg-install-ios-x" type="button" aria-label="Close">&times;</button>
</div>
<style>
#fdg-install{position:fixed;right:calc(12px + env(safe-area-inset-right,0px));
  bottom:calc(12px + env(safe-area-inset-bottom,0px));z-index:2147483000;
  display:flex;align-items:stretch;gap:0;font-family:system-ui,sans-serif}
#fdg-install[hidden],#fdg-install-ios[hidden]{display:none!important}
#fdg-install-btn{background:#0a2e1a;color:#39ff88;border:1px solid #39ff88;
  border-radius:999px 0 0 999px;padding:10px 8px 10px 16px;font-size:14px;font-weight:700;
  letter-spacing:.04em;cursor:pointer;box-shadow:0 4px 18px rgba(0,0,0,.55)}
#fdg-install-x{background:#0a2e1a;color:#9fd8b4;border:1px solid #39ff88;border-left:none;
  border-radius:0 999px 999px 0;padding:10px 12px 10px 4px;font-size:16px;cursor:pointer;
  box-shadow:0 4px 18px rgba(0,0,0,.55)}
#fdg-install-ios{position:fixed;left:50%;transform:translateX(-50%);
  bottom:calc(16px + env(safe-area-inset-bottom,0px));z-index:2147483000;max-width:88vw;
  background:#0a2e1a;color:#e8f5e9;border:1px solid #39ff88;border-radius:14px;
  padding:14px 18px;font-family:system-ui,sans-serif;font-size:15px;line-height:1.45;
  box-shadow:0 6px 24px rgba(0,0,0,.6);text-align:center}
#fdg-install-ios-x{background:none;border:none;color:#9fd8b4;font-size:18px;cursor:pointer;
  margin-left:8px;vertical-align:middle}
</style>
<script>
(function(){
  'use strict';
  if ('serviceWorker' in navigator) {
    window.addEventListener('load', function(){
      navigator.serviceWorker.register('sw.js').catch(function(){});
    });
  }
  var standalone = (window.matchMedia && window.matchMedia('(display-mode: standalone)').matches)
    || window.navigator.standalone === true;
  if (standalone) return;                       // already installed: no pill, ever
  var KEY = 'fdg-install-dismissed:' + location.pathname;
  try { if (sessionStorage.getItem(KEY)) return; } catch(e){}
  var wrap = document.getElementById('fdg-install');
  var btn = document.getElementById('fdg-install-btn');
  var iosBox = document.getElementById('fdg-install-ios');
  var deferred = null;
  var isIOS = /iphone|ipad|ipod/i.test(navigator.userAgent)
    || (navigator.platform === 'MacIntel' && navigator.maxTouchPoints > 1);
  function show(){ wrap.hidden = false; }
  function hide(){ wrap.hidden = true; iosBox.hidden = true; }
  window.addEventListener('beforeinstallprompt', function(e){
    e.preventDefault(); deferred = e; show();
  });
  window.addEventListener('appinstalled', function(){ deferred = null; hide(); });
  if (isIOS) show();                            // iOS has no beforeinstallprompt
  btn.addEventListener('click', function(){
    if (deferred) {
      deferred.prompt();
      deferred.userChoice.then(function(c){
        if (c && c.outcome === 'accepted') hide();
        deferred = null;
      }).catch(function(){ deferred = null; });
    } else if (isIOS) {
      iosBox.hidden = false;
    }
  });
  document.getElementById('fdg-install-x').addEventListener('click', function(){
    hide();
    try { sessionStorage.setItem(KEY, '1'); } catch(e){}
  });
  document.getElementById('fdg-install-ios-x').addEventListener('click', function(){
    iosBox.hidden = true;
  });
})();
</script>
<!-- FDG-PWA:BODY:END -->"""


def _replace_or_insert(html, tag, block, before):
    pat = re.compile(r"<!-- FDG-PWA:%s:START -->.*?<!-- FDG-PWA:%s:END -->" % (tag, tag), re.S)
    if pat.search(html):
        return pat.sub(lambda m: block, html, count=1)
    idx = html.lower().rfind(before)
    if idx == -1:
        return html + "\n" + block + "\n"
    return html[:idx] + block + "\n" + html[idx:]


def inject_html(cfg, folder):
    path = os.path.join(folder, "index.html")
    with open(path, encoding="utf-8") as f:
        html = f.read()
    head = HEAD_BLOCK.replace("__THEME__", cfg["theme"]).replace("__SHORT__", cfg["short_name"])
    label = "Install Free Dumb Games" if cfg.get("hub") else "Install app"
    body = BODY_BLOCK.replace("__LABEL__", label)
    html = _replace_or_insert(html, "HEAD", head, "</head>")
    html = _replace_or_insert(html, "BODY", body, "</body>")
    with open(path, "w", encoding="utf-8") as f:
        f.write(html)


def run_target(slug, version=None):
    cfg = TARGETS[slug]
    if version is None:
        version = cfg.get("version", 1)
    folder = cfg["dir"] if os.path.isabs(cfg["dir"]) else os.path.join(TREE, cfg["dir"])
    folder = os.path.normpath(folder)
    if not os.path.isfile(os.path.join(folder, "index.html")):
        raise SystemExit("ERROR: no index.html in %s (target %s)" % (folder, slug))
    write_icons(cfg, folder)
    write_manifest(cfg, folder)
    write_sw(cfg, folder, version)
    inject_html(cfg, folder)
    print("%-26s %s  cache=%s-v%d  orientation=%s" % (slug, folder, cfg["cache"], version, cfg["orientation"]))


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("target", help="'all', 'list', or a target slug: " + ", ".join(TARGETS))
    ap.add_argument("--version", type=int, default=None,
                    help="cache version stamped into sw.js. Default: each target's own "
                         "version (hub=2, games=1). Pass explicitly to force old caches out.")
    args = ap.parse_args()
    if args.target == "list":
        for slug in TARGETS:
            print(slug + ("   (excluded from 'all')" if slug in ALL_EXCLUDES else ""))
        return
    if args.target == "all":
        slugs = [s for s in TARGETS if s not in ALL_EXCLUDES]
    elif args.target in TARGETS:
        slugs = [args.target]
    else:
        ap.error("unknown target %r" % args.target)
    expanded = []
    for slug in slugs:
        expanded.append(slug)
        for extra in ALSO_RUN.get(slug, []):
            if extra not in expanded and extra not in slugs:
                expanded.append(extra)
    slugs = expanded
    decode_b64_assets()
    for slug in slugs:
        run_target(slug, args.version)
    print("Done: %d target(s). Nothing deployed — stage/commit is a separate step." % len(slugs))


if __name__ == "__main__":
    main()
