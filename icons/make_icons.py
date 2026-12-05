"""Draw the site's icons from the pendant's own front view.

    python icons/make_icons.py

The mark is the 1.51 ct pendant with 21 halo stones, drawn from its layout in
research/pear-halo-cad/cad/layout.json: the traced pear, the halo stones where the CAD puts
them, the shared beads, the five claws and the two chain loops, on plum.  Writes, next to
this file:

    icon.svg              tab icon: a plum tile, drawn plainly enough to read at 16 px
    favicon.ico           the same at 16, 32 and 48 px, for browsers without SVG icons
    apple-touch-icon.png  180 px home-screen icon for iPhone and iPad, square to the edge; iOS rounds it
    icon-192.png, icon-512.png, icon-maskable-512.png   the icons site.webmanifest lists, for Android
    artwork.svg           the full drawing the PNGs come from

The PNGs are drawn by Google Chrome without a window.  Set CHROME to its executable if it is
not in the usual macOS place.
"""
import csv
import json
import math
import os
import subprocess
import sys
import tempfile
from pathlib import Path

import numpy as np
from PIL import Image

HERE = Path(__file__).resolve().parent
CAD = HERE.parent / "research" / "pear-halo-cad" / "cad"
PENDANT = "151-21"
CHROME = ("/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
          "~/Applications/Google Chrome.app/Contents/MacOS/Google Chrome")

# The centre stone's pink from its darkest facet to its lightest, around the renders' (230, 173, 176).
PINK = [(0, (174, 84, 100)), (.35, (219, 131, 139)), (.6, (240, 173, 174)), (.82, (250, 210, 209)),
        (1, (255, 242, 244))]
LIGHT = np.array([-.6, .8])   # light from the upper left, seen face-up
MELEE = ("#ffffff", "#b2b6c4", "#eceef4", "#9ca1b1", "#fdfdff", "#c6c9d5", "#e2e4ec", "#a8acbb")   # a halo stone's wedges


def color(rgb):
    return "#%02x%02x%02x" % tuple(round(c) for c in rgb)


def pink(level):
    level = min(1.0, max(0.0, level))
    for (a, low), (b, high) in zip(PINK, PINK[1:]):
        if level <= b:
            t = (level - a) / (b - a)
            return color([x + (y - x) * t for x, y in zip(low, high)])
    return color(PINK[-1][1])


def load():
    layout = next(v for v in json.loads((CAD / "layout.json").read_text()) if v["key"] == PENDANT)
    with open(CAD / f"pear-{PENDANT}-melee.csv", newline="") as f:
        lean = {row["id"]: float(row["lean_deg"]) for row in csv.DictReader(f) if row["type"] == "melee"}
    layout["leans"] = [lean[f"M{i + 1:02}"] for i in range(len(layout["melee"]))]
    return layout


class View:
    """Millimetres, y toward the point, to the drawing's units, y down."""

    def __init__(self, layout, size, height, middle):
        rim = np.asarray(layout["rim"])
        low, high = rim[:, 1].min(), rim[:, 1].max()
        self.s = height / (high - low)
        self.ox = size / 2
        self.oy = middle + self.s * (low + high) / 2

    def __call__(self, x, y):
        return self.ox + self.s * x, self.oy - self.s * y

    def points(self, ring):
        return " ".join(f"{x:.2f},{y:.2f}" for x, y in (self(*p) for p in ring))

    def path(self, ring):
        return "M" + self.points(ring).replace(" ", " L") + "Z"


def resample(ring, count):
    """`count` points at equal steps round a closed ring, the first at its point."""
    ring = np.asarray(ring, float)
    ring = np.roll(ring, -int(np.argmax(ring[:, 1])), axis=0)
    closed = np.vstack([ring, ring[:1]])
    run = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(closed, axis=0), axis=1))])
    at = np.linspace(0, run[-1], count, endpoint=False)
    return np.column_stack([np.interp(at, run, closed[:, 0]), np.interp(at, run, closed[:, 1])])


def crown(pear, length, table):
    """A brilliant's crown seen face-up: the table, 8 stars, 8 kites and 16 upper girdle facets.

    Each comes with how light it shows, from 0 to 1, lit from the upper left with neighbours
    alternating the way a cut stone flashes.
    """
    ring = resample(pear, 16)
    girdle, between = ring[0::2], ring[1::2]
    centre = np.array([0, .43 * length])
    corner = centre + table * (girdle - centre)
    star = centre + .80 * (between - centre)

    def facing(poly):
        out = np.mean(poly, axis=0) - centre
        return float(out @ LIGHT / np.linalg.norm(LIGHT) / (np.linalg.norm(out) + 1e-9))

    found = [("table", 0, corner, .64)]
    for k in range(8):
        n = (k + 1) % 8
        flip = 1 if k % 2 == 0 else -1
        poly = np.array([corner[k], corner[n], star[k]])
        found.append(("star", k, poly, .58 + .22 * facing(poly) + .13 * flip))
        poly = np.array([corner[k], star[k - 1], girdle[k], star[k]])
        found.append(("kite", k, poly, .48 + .34 * facing(poly) - .21 * flip))
        for j, poly in enumerate((np.array([star[k], girdle[k], between[k]]),
                                  np.array([star[k], between[k], girdle[n]]))):
            found.append(("girdle", 2 * k + j, poly, .44 + .30 * facing(poly) + .23 * (1 if (k + j) % 2 == 0 else -1)))
    flash = {("kite", 1): .98, ("star", 0): .92, ("girdle", 4): .96, ("kite", 5): .10, ("girdle", 12): .14}
    return [(kind, k, poly, flash.get((kind, k), level)) for kind, k, poly, level in found]


DEFS = """
<linearGradient id="bg" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#5c3449"/><stop offset="1" stop-color="#26131d"/></linearGradient>
<radialGradient id="glow" cx="50%" cy="50%" r="50%"><stop offset="0" stop-color="#f2a9bf" stop-opacity=".34"/><stop offset=".55" stop-color="#d9849f" stop-opacity=".10"/><stop offset="1" stop-color="#d9849f" stop-opacity="0"/></radialGradient>
<linearGradient id="metal" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="#f4f2f6"/><stop offset=".55" stop-color="#c9c5cf"/><stop offset="1" stop-color="#8e8996"/></linearGradient>
<linearGradient id="rail" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="#d9d5de"/><stop offset="1" stop-color="#8f8a97"/></linearGradient>
<radialGradient id="bead" cx="36%" cy="32%" r="70%"><stop offset="0" stop-color="#ffffff"/><stop offset=".5" stop-color="#cdc9d2"/><stop offset="1" stop-color="#7e7987"/></radialGradient>
<linearGradient id="sheen" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="#ffffff" stop-opacity=".22"/><stop offset=".45" stop-color="#ffffff" stop-opacity="0"/><stop offset="1" stop-color="#5a1f33" stop-opacity=".16"/></linearGradient>
<filter id="blur" x="-30%" y="-30%" width="160%" height="160%"><feGaussianBlur stdDeviation="BLUR"/></filter>
"""


def star_points(x, y, radius, inner=.22):
    """A four-pointed glint."""
    pts = []
    for i in range(8):
        r = radius if i % 2 == 0 else radius * inner
        a = math.pi / 4 * i - math.pi / 2
        pts.append(f"{x + r * math.cos(a):.2f},{y + r * math.sin(a):.2f}")
    return " ".join(pts)


def chain(view, eye, side, size):
    """Cable chain from the top of a loop's bore, up and out past the top edge."""
    x, y = view(*eye["xy"])
    start = np.array([x, y - eye["inner"] * view.s * .3])
    end = np.array([x + side * y * .66, -.08 * size])
    bend = np.array([x + side * y * .10, y * .42])
    t = np.linspace(0, 1, 400)[:, None]
    curve = (1 - t) ** 2 * start + 2 * (1 - t) * t * bend + t ** 2 * end
    run = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(curve, axis=0), axis=1))])
    step = .80 * view.s
    shadows, links = [], []
    for i, at in enumerate(np.arange(0, run[-1], step)):
        a = np.array([np.interp(at, run, curve[:, 0]), np.interp(at, run, curve[:, 1])])
        b = np.array([np.interp(at + step, run, curve[:, 0]), np.interp(at + step, run, curve[:, 1])])
        mid, angle = (a + b) / 2, math.degrees(math.atan2(*(b - a)[::-1]))
        rot = f'transform="rotate({angle:.1f} {mid[0]:.1f} {mid[1]:.1f})"'
        wire = .15 * view.s
        if i % 2 == 0:   # a link seen flat: an open oval
            shape = (f'<ellipse cx="{mid[0]:.1f}" cy="{mid[1]:.1f}" rx="{step * .62:.1f}" ry="{step * .34:.1f}" '
                     f'fill="none" {rot}')
        else:            # a link seen edge-on: a short bar
            shape = (f'<line x1="{mid[0] - step * .62:.1f}" y1="{mid[1]:.1f}" x2="{mid[0] + step * .62:.1f}" '
                     f'y2="{mid[1]:.1f}" stroke-linecap="round" {rot}')
        shadows.append(f'{shape} stroke="#2a1520" stroke-width="{wire + 3:.1f}"/>')
        links.append(f'{shape} stroke="#d8d4dc" stroke-width="{wire:.1f}"/>')
    return "\n".join(shadows + links)


def draw(layout, *, size, height, middle, detail, tile):
    """The whole mark as SVG.  `detail` adds the chain, loops, beads, claws, facets and glints."""
    v = View(layout, size, height, middle)
    s = v.s
    length = max(p[1] for p in layout["pear"])
    out = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {size} {size}">',
           "<defs>" + DEFS.replace("BLUR", f"{size * .016:.1f}")]
    if tile:
        out.append(f'<clipPath id="tile"><rect width="{size}" height="{size}" rx="{size * .225:.2f}"/></clipPath>')
    out.append(f'<clipPath id="pear"><path d="{v.path(layout["pear"])}"/></clipPath></defs>')
    out.append('<g clip-path="url(#tile)">' if tile else "<g>")
    out.append(f'<rect width="{size}" height="{size}" fill="url(#bg)"/>')
    cx, cy = v(0, (np.asarray(layout["rim"])[:, 1].min() + np.asarray(layout["rim"])[:, 1].max()) / 2)
    out.append(f'<circle cx="{cx:.1f}" cy="{cy:.1f}" r="{height * .78:.1f}" fill="url(#glow)"/>')
    if detail:
        for eye, side in zip(layout["eyes"], (1, -1)):
            out.append(chain(v, eye, side, size))
        out.append(f'<path d="{v.path(layout["rim"][::2])}" fill="#12060c" opacity=".55" filter="url(#blur)" '
                   f'transform="translate(0 {size * .022:.1f})"/>')
        for eye in layout["eyes"]:
            x, y = v(*eye["xy"])
            big, small = eye["outer"] * s, eye["inner"] * s
            ring = (f"M{x - big:.2f},{y:.2f}a{big:.2f},{big:.2f} 0 1,0 {2 * big:.2f},0a{big:.2f},{big:.2f} 0 1,0 {-2 * big:.2f},0Z"
                    f"M{x - small:.2f},{y:.2f}a{small:.2f},{small:.2f} 0 1,0 {2 * small:.2f},0a{small:.2f},{small:.2f} 0 1,0 {-2 * small:.2f},0Z")
            out.append(f'<path d="{ring}" fill="url(#metal)" fill-rule="evenodd" stroke="#5e5866" stroke-width="{s * .045:.2f}"/>')
    edge = s * (.05 if detail else .09)
    out.append(f'<path d="{v.path(layout["rim"][::2 if detail else 6])}" fill="url(#rail)" stroke="#5e5866" '
               f'stroke-width="{edge:.2f}" stroke-linejoin="round"/>')

    # The pear: its crown facets, a sheen over them and its girdle.
    out.append('<g clip-path="url(#pear)">')
    if detail:
        facets = crown(layout["pear"], length, .60)
        for kind, k, poly, level in facets:
            out.append(f'<polygon points="{v.points(poly)}" fill="{pink(level)}" stroke="#fbe2e7" '
                       f'stroke-opacity=".55" stroke-width="{s * .035:.2f}" stroke-linejoin="round"/>')
        # Through the table, the pavilion's mains flash light and dark from the culet outward.
        table = facets[0][2]
        culet = np.array([0, .43 * length])
        rim = resample(layout["pear"], 8)
        out.append(f'<clipPath id="table"><polygon points="{v.points(table)}"/></clipPath><g clip-path="url(#table)">')
        for k in range(8):
            wedge = np.array([culet, rim[k], rim[(k + 1) % 8]])
            light = k in (0, 1, 6)
            out.append(f'<polygon points="{v.points(wedge)}" fill="{"#fff4f6" if light else "#a9485f"}" '
                       f'fill-opacity="{.30 if light else .22 if k % 2 else .12}"/>')
        out.append("</g>")
    else:
        out.append(f'<path d="{v.path(layout["pear"])}" fill="{pink(.52)}"/>')
        for kind, k, poly, level in crown(layout["pear"], length, .60):
            if kind == "table" or (kind == "kite" and k in (1, 2, 7)):
                out.append(f'<polygon points="{v.points(poly)}" fill="{pink(.80 if kind == "table" else .92)}"/>')
            elif kind == "kite" and k in (4, 5):
                out.append(f'<polygon points="{v.points(poly)}" fill="{pink(.30)}"/>')
    out.append(f'<path d="{v.path(layout["pear"])}" fill="url(#sheen)"/></g>')
    out.append(f'<path d="{v.path(layout["pear"])}" fill="none" stroke="#9c4a5e" stroke-width="{s * (.04 if detail else .07):.2f}"/>')

    # The halo stones, each foreshortened by its lean, then the beads they share.
    r = float(layout["diameter"]) / 2 * s
    for i, ((x, y), (nx, ny), lean) in enumerate(zip(layout["melee"], layout["melee_normals"], layout["leans"])):
        X, Y = v(x, y)
        turn = math.degrees(math.atan2(-ny, nx))
        squash = math.cos(math.radians(lean))
        group = [f'<g transform="translate({X:.2f} {Y:.2f}) rotate({turn:.1f}) scale({squash:.3f} 1)">']
        if detail:
            # A round brilliant face-up: eight wedges that flash light and dark, and the table over them.
            spin = math.radians((i * 7 % 18) * 2.5)
            for w, tone in enumerate(MELEE):
                a, b = spin + math.pi / 4 * w, spin + math.pi / 4 * (w + 1)
                group.append(f'<path d="M0,0L{r * math.cos(a):.2f},{r * math.sin(a):.2f}A{r:.2f},{r:.2f} 0 0,1 '
                             f'{r * math.cos(b):.2f},{r * math.sin(b):.2f}Z" fill="{tone}"/>')
            table = [(r * .5 * math.cos(spin + math.pi / 4 * w + math.pi / 8),
                      r * .5 * math.sin(spin + math.pi / 4 * w + math.pi / 8)) for w in range(8)]
            group.append('<polygon points="' + " ".join(f"{a:.2f},{b:.2f}" for a, b in table)
                         + f'" fill="#eef0f5" fill-opacity=".82" stroke="#bfc2ce" stroke-width="{s * .02:.2f}"/>')
            group.append(f'<circle r="{r:.2f}" fill="none" stroke="#6e6977" stroke-width="{s * .035:.2f}"/>')
        else:
            group.append(f'<circle r="{r:.2f}" fill="#f6f6f9" stroke="#b3aebb" stroke-width="{s * .03:.2f}"/>')
        group.append("</g>")
        out.extend(group)
        if detail and i % 4 == 1:
            out.append(f'<polygon points="{star_points(X - r * .25, Y - r * .28, r * .55)}" fill="#ffffff" opacity=".85"/>')
    if detail:
        for p in layout["prongs"]:
            X, Y = v(*p["xy"])
            out.append(f'<circle cx="{X:.2f}" cy="{Y:.2f}" r="{p["diameter"] / 2 * s:.2f}" fill="url(#bead)" '
                       f'stroke="#5e5866" stroke-width="{s * .02:.2f}"/>')
        for claw in layout["claws"]:
            root, normal = np.array(claw["root"]), np.array(claw["normal"])
            # Drawn a little slimmer than the CAD's claws, which read heavy at this size.
            across, w = np.array([-normal[1], normal[0]]), claw["half_width"] * .8
            reach = float(layout["claw_reach"]) * .8
            tip = root - normal * reach
            pts = [root + normal * .10 + across * w, root - normal * reach * .45 + across * w * .95, tip,
                   root - normal * reach * .45 - across * w * .95, root + normal * .10 - across * w]
            (a, b, c, d, e) = [v(*p) for p in pts]
            out.append(f'<path d="M{a[0]:.2f},{a[1]:.2f}Q{b[0]:.2f},{b[1]:.2f} {c[0]:.2f},{c[1]:.2f}'
                       f'Q{d[0]:.2f},{d[1]:.2f} {e[0]:.2f},{e[1]:.2f}Z" fill="url(#metal)" stroke="#5e5866" '
                       f'stroke-width="{s * .03:.2f}" stroke-linejoin="round"/>')
        gx, gy = v(-1.05, .70 * length)
        out.append(f'<polygon points="{star_points(gx, gy, s * .55)}" fill="#ffffff" opacity=".9"/>')
    out.append("</g></svg>")
    return "\n".join(out)


def chrome():
    places = [os.environ.get("CHROME"), *(str(Path(p).expanduser()) for p in CHROME)]
    found = next((p for p in places if p and Path(p).exists()), None)
    assert found, "Google Chrome not found: set CHROME to its executable"
    return found


def rasterize(svg, size, out, scratch):
    """Draw an SVG at `size` pixels square with Chrome, keeping its transparency."""
    scratch = Path(scratch).resolve()
    name = f"{out.stem}-{size}"
    (scratch / f"{name}.svg").write_text(svg)
    page = scratch / f"{name}.html"
    page.write_text(f'<!doctype html><body style="margin:0;background:transparent">'
                    f'<img src="{name}.svg" width="{size}" height="{size}" style="display:block"></body>')
    window = max(size, 256)
    shot = scratch / f"{name}-shot.png"
    subprocess.run([chrome(), "--headless", "--disable-gpu", "--hide-scrollbars", "--no-first-run",
                    "--no-default-browser-check", "--use-mock-keychain", "--force-device-scale-factor=1",
                    "--default-background-color=00000000", "--virtual-time-budget=3000",
                    f"--user-data-dir={scratch / 'profile'}", f"--window-size={window},{window}",
                    f"--screenshot={shot}", page.as_uri()], check=True, capture_output=True, timeout=180)
    with Image.open(shot) as image:
        image.convert("RGBA").crop((0, 0, size, size)).save(out)


def main(scratch=None):
    layout = load()
    full = dict(size=1024, height=650, middle=560, detail=True)
    artwork = draw(layout, tile=False, **full)
    rounded = draw(layout, tile=True, **full)
    icon = draw(layout, size=64, height=53, middle=32, detail=False, tile=True)
    (HERE / "artwork.svg").write_text(artwork + "\n")
    (HERE / "icon.svg").write_text(icon + "\n")
    with tempfile.TemporaryDirectory() as temp:
        work = Path(scratch or temp)
        work.mkdir(parents=True, exist_ok=True)
        rasterize(artwork, 180, HERE / "apple-touch-icon.png", work)
        rasterize(artwork, 512, HERE / "icon-maskable-512.png", work)
        rasterize(rounded, 192, HERE / "icon-192.png", work)
        rasterize(rounded, 512, HERE / "icon-512.png", work)
        for png in ("icon-192.png", "icon-512.png"):
            with Image.open(HERE / png) as image:
                image.load()
            image.save(HERE / png, optimize=True)
        small = []
        for px in (16, 32, 48):
            rasterize(icon, px, work / f"favicon-{px}.png", work)
            small.append(Image.open(work / f"favicon-{px}.png"))
        small[-1].save(HERE / "favicon.ico", sizes=[(16, 16), (32, 32), (48, 48)], append_images=small[:-1])
        for png in ("apple-touch-icon.png", "icon-maskable-512.png"):   # iOS turns transparency black
            with Image.open(HERE / png) as image:
                assert image.getextrema()[3][0] == 255, f"{png} must be opaque"
                image.convert("RGB").save(HERE / png, optimize=True)
    manifest = {
        "name": "Pink Pear",
        "short_name": "Pink Pear",
        "icons": [
            {"src": "icon-192.png", "sizes": "192x192", "type": "image/png"},
            {"src": "icon-512.png", "sizes": "512x512", "type": "image/png"},
            {"src": "icon-maskable-512.png", "sizes": "512x512", "type": "image/png", "purpose": "maskable"},
        ],
        "background_color": "#26131d",
    }
    (HERE / "site.webmanifest").write_text(json.dumps(manifest, indent=2) + "\n")
    print("icons written to", HERE)


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else None)
