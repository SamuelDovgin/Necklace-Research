"""Create labeled plan drawings and a same-scale comparison of the Blender renders."""
import json
import math
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import Circle, Polygon
import numpy as np

OUT = Path(__file__).resolve().parent / "files"
MODELS = json.loads((OUT / "front-geometry.json").read_text())
PAPER = "#f7f7fa"
INK = "#202734"
SUB = "#4d5768"
PLATINUM = "#e2e4eb"
PINK = "#efc4d8"
STONE = "#fcfdff"
EDGE = "#8492a6"
INNER = "#5a6477"
OUTER = "#9ea7b9"
TEAL = "#126b68"


def text(fig, x, y, value, size, *, color=INK, weight="normal", ha="left"):
    fig.text(x, y, value, size=size, color=color, weight=weight, ha=ha, va="center")


def draw_plan(ax, model, *, detail=False):
    def polygon(points, fill, outline, lw):
        ax.add_patch(Polygon(points, facecolor=fill, edgecolor=outline, lw=lw))

    polygon(model["rim"], PLATINUM, EDGE, 1.0)
    polygon(model["pear"], PINK, "#aa537a", 1.1)
    for ring in model["rings"]:
        for radius, fill in [(ring["outer"], PLATINUM), (ring["inner"], PAPER)]:
            ax.add_patch(Circle(ring["xy"], radius, facecolor=fill, edgecolor=EDGE, lw=.95))
    for i, xy in enumerate(model["melee"], 1):
        ax.add_patch(Circle(xy, model["diameter"]/2, facecolor=STONE, edgecolor=EDGE, lw=.8))
        if not detail:
            ax.text(*xy, f"{i:02}", ha="center", va="center", size=7.2, color=SUB)
    for bead in model["beads"]:
        color = INNER if bead["side"] == "inner" else OUTER
        ax.add_patch(Circle(bead["xy"], bead["diameter"]/2,
                            facecolor=color, edgecolor=INNER, lw=.60, zorder=3))
    for outline in model["claws"]:
        polygon(outline, "#d0d4de", "#536177", .9)
    ax.set_aspect("equal")
    ax.axis("off")


def dimension(ax, first, last, label, where, rotation=0):
    ax.annotate("", xy=last, xytext=first,
                arrowprops=dict(arrowstyle="<->", color=SUB, lw=.85,
                                shrinkA=0, shrinkB=0, mutation_scale=8))
    ax.text(*where, label, ha="center", va="center", size=9, color=INK, rotation=rotation)


def mark_gap(ax, start, end):
    a, b = np.asarray(start), np.asarray(end)
    ax.plot([a[0], b[0]], [a[1], b[1]], color=TEAL, lw=2, solid_capstyle="round", zorder=5)
    ax.scatter([a[0], b[0]], [a[1], b[1]], s=7, color=TEAL, zorder=5)


def technical(model):
    fig = plt.figure(figsize=(10.8, 8), facecolor=PAPER)
    fig.lines.append(plt.Line2D([.05, .95], [.856, .856], transform=fig.transFigure,
                                lw=1, color="#d6dbe4"))
    text(fig, .05, .940, f"{model['carats']} ct pink pear halo", 23, weight="bold")
    text(fig, .05, .893, "Orthographic front  •  Millimeters  •  Pendant body and attachments", 11, color=SUB)
    main = fig.add_axes((.03, .065, .53, .76))
    draw_plan(main, model)
    measures = model["measures"]
    body_x = measures["body_width"] / 2
    top = max(y for _, y in model["rim"])
    bottom = min(y for _, y in model["rim"])
    main.set(xlim=(-6.35, 6.35), ylim=(bottom-1.7, top+.62))
    low = bottom-.75
    dimension(main, (-body_x, low), (body_x, low), f"{measures['body_width']:.2f} mm",
              (0, low-.38))
    for x in (-body_x, body_x):
        main.plot([x, x], [low-.12, low+.22], color=SUB, lw=.8)
    right = body_x+.57
    dimension(main, (right, bottom), (right, top), f"{measures['body_height']:.2f} mm",
              (right+.38, (top+bottom)/2), rotation=90)
    for y in (top, bottom):
        main.plot([right-.12, right+.20], [y, y], color=SUB, lw=.8)
    y = bottom-.28
    main.plot([-5.57, -3.57], [y, y], color=INK, lw=1.7, solid_capstyle="butt")
    main.text(-4.57, y+.24, "2 mm", ha="center", va="bottom", size=8.5, color=INK)

    text(fig, .58, .807, "Shared-prong detail", 15, weight="bold")
    text(fig, .58, .771, "Two beads span each neighboring pair.", 9.8, color=SUB)
    detail = fig.add_axes((.58, .477, .37, .262))
    draw_plan(detail, model, detail=True)
    a, b = np.asarray(model["melee"])[5:7]
    diameter = model["diameter"]
    direction = (b-a)/math.dist(a, b)
    mark_gap(detail, a + direction * diameter/2, b - direction * diameter/2)
    p = np.asarray(model["openings"][5])
    direction = (a-p)/math.dist(a, p)
    mark_gap(detail, p, a-direction*diameter/2)
    mid = (a+b)/2
    detail.set(xlim=(mid[0]-1.6, mid[0]+1.42), ylim=(mid[1]-1.32, mid[1]+1.32))
    text(fig, .58, .451, "●  Inner bead", 9, color=INNER)
    text(fig, .719, .451, "●  Outer bead", 9, color="#778296")
    text(fig, .852, .451, "●  Girdle gap", 9, color=TEAL)

    rows = [
        ("Center stone (L × W × D)", f"{model['length']:.2f} × {model['width']:.2f} × {model['depth']:.2f}"),
        ("White round melee", f"21 × Ø {diameter:.2f}"),
        ("Center to melee", f"{measures['center_clearance_min']:.3f}"),
        ("Melee to melee", f"{measures['melee_clearance']:.3f}"),
        ("Shared beads", f"42 × Ø {measures['bead_diameter']:.2f}"),
        ("Bead overlap onto each melee", f"{measures['bead_overlap']:.2f}"),
        ("Outer metal allowance", f"{measures['rim_allowance']:.2f}"),
    ]
    for i, (label, value) in enumerate(rows):
        y = .397 - i * .044
        fig.lines.append(plt.Line2D([.58, .95], [y-.020, y-.020], transform=fig.transFigure,
                                    lw=.55, color="#d6dbe4"))
        text(fig, .58, y, label, 9.8, color=SUB)
        text(fig, .95, y, value, 10, weight="bold", ha="right")
    text(fig, .05, .044, "Pink pear outline fitted to inspiration and IGI dimensions.  •  Front-view study for jeweler review.", 8.5, color=SUB)
    fig.savefig(OUT / f"pear-{model['key']}-spacing.png", dpi=175, facecolor=PAPER)
    plt.close(fig)


def comparison():
    fig = plt.figure(figsize=(11.5, 7.1), facecolor=PAPER)
    text(fig, .05, .943, "Pink pear halo pendant", 24, weight="bold")
    text(fig, .95, .943, "FRONT VIEWS  /  SAME SCALE", 9, color=SUB, ha="right")
    for index, model in enumerate(MODELS):
        x = .05 + index*.463
        ax = fig.add_axes((x, .150, .437, .715))
        ax.imshow(plt.imread(OUT / f"pear-{model['key']}-front.png"))
        ax.axis("off")
        cx = x+.2185
        measures = model["measures"]
        text(fig, cx, .109, f"{model['carats']} ct", 16, weight="bold", ha="center")
        text(fig, cx, .063, f"21 × Ø {model['diameter']:.2f} mm melee   ·   "
             f"{measures['body_height']:.2f} × {measures['body_width']:.2f} mm body",
             10, color=SUB, ha="center")
    fig.savefig(OUT / "pear-halo-comparison.png", dpi=170, facecolor=PAPER)
    plt.close(fig)


if __name__ == "__main__":
    for model in MODELS:
        technical(model)
    comparison()
