"""Sheets and web images for the pendants, from the Blender renders.

Run after build_blender.py:

    python make_plates.py            every variant that has been rendered
    python make_plates.py 106-29     plates for the named ones only

For each variant: WebP copies of its four views for the page, and a one-page plate with its
measurements.  For each stone: one sheet, as PNG and WebP, that sets all of its halo options side
by side at the same scale.  variants.js lists every built variant for the page.  The comparison
sheets and variants.js always cover everything that has been built.
"""
import json
import sys
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from PIL import Image

ROOT = Path(__file__).resolve().parent
ART = ROOT / "assets"
CAD = ROOT / "cad"
RENDERS = CAD / "build" / "renders"
PAPER = "#fcf8f7"
PLUM = "#412633"
MUTED = "#5a5155"
RULE = "#dcced3"
VIEWS = [("front", "Front"), ("angle", "Three-quarter"), ("side", "Side"), ("rear", "Back")]
FRAME_MM = 16.8                     # height of a render, from build_blender.py
COMPARE = [("front", "Front", 10.4), ("side", "Side", 10.4), ("rear", "Back", 10.4)]   # view, label, mm across
COMPARE_HEIGHT = 14.2               # mm of each render kept on the comparison sheets


def built():
    """Laid-out variants that have measurements and all four renders, in the order of pendant.json."""
    found = []
    for model in json.loads((CAD / "layout.json").read_text()):
        stem = f"pear-{model['key']}"
        measures = CAD / f"{stem}-measurements.json"
        if measures.exists() and all((RENDERS / f"{stem}-{view}.png").exists() for view, _ in VIEWS):
            found.append((model, json.loads(measures.read_text())))
    return found


def halo(model):
    return f"{model['count']} × {model['diameter']:.2f} mm"


def label(model):
    """What tells a variant from the others of its stone: the halo count, unless it was given an id of its own."""
    stone, key = model["stone"], model["key"]
    return str(model["count"]) if key == f"{stone}-{model['count']}" else key.removeprefix(f"{stone}-")


def add_view(fig, image, bounds, caption=None):
    ax = fig.add_axes(bounds)
    ax.imshow(image)
    ax.axis("off")
    if caption:
        fig.text(bounds[0] + bounds[2] / 2, bounds[1] - .021, caption, ha="center", va="top", fontsize=12, color=PLUM)


def web_images(model):
    stem = f"pear-{model['key']}"
    for view, _ in VIEWS:
        with Image.open(RENDERS / f"{stem}-{view}.png") as image:
            image.convert("RGB").save(ART / f"{stem}-{view}.webp", quality=89, method=6)


def plate(model, m):
    stem = f"pear-{model['key']}"
    center = m["center"]
    fig = plt.figure(figsize=(15, 6.5), facecolor=PAPER)
    fig.text(.036, .913, f"{model['carats']} ct pink pear · halo of {halo(model)}", color=PLUM, fontsize=26)
    fig.text(.036, .857, f"Pt950 · IGI {center['report']} · {center['length']:.2f} × {center['width']:.2f} × "
             f"{center['depth']:.2f} mm · {m['halo_edge']} halo edge, {m['halo_rim']:.2f} mm outside the stones · "
             "tapered open gallery", color=MUTED, fontsize=12)
    for i, (view, title) in enumerate(VIEWS):
        with Image.open(RENDERS / f"{stem}-{view}.png") as image:
            add_view(fig, image.convert("RGB"), (.028 + .238 * i, .285, .23, .535), title)
    fig.lines.append(plt.Line2D([.036, .964], [.212, .212], transform=fig.transFigure, color=RULE, lw=1))
    details = [
        ("Pendant body", f"{m['body_height']:.2f} × {m['body_width']:.2f} × {m['overall_depth']:.2f} mm"),
        ("White round melee", f"{halo(model)} · {m['melee_total_carats']:.2f} ct"),
        ("Pear to halo / melee to melee", f"{m['center_margin']:.2f} / {m['melee_spacing']:.2f} mm"),
        ("Pt950 body", f"{m['metal_volume_mm3']:.1f} mm³ · {m['metal_mass_g']:.2f} g"),
    ]
    for i, (title, value) in enumerate(details):
        x = .036 + i * .238
        fig.text(x, .164, title, fontsize=9.5, color=MUTED)
        fig.text(x, .122, value, fontsize=12, color=PLUM)
    bow = f" and bows {m['halo_bow']:.2f} mm with the pear" if m["halo_bow"] else ""
    fig.text(.036, .056, f"Halo leans {m['halo_tilt_deg']:.0f}°{bow} · {m['claws']} claws · {m['prongs']} shared beads · "
             f"back {m['back_thickness']:.2f} mm thick, {m['back_gap']:.2f} mm behind the halo on "
             f"{m['struts']} gallery bars · 2 × {m['eye_bore']:.2f} mm chain eyes · Blender and JewelCraft, CAD for bench review",
             fontsize=8.5, color=MUTED)
    fig.savefig(ART / f"{stem}-plate.png", dpi=174, facecolor=PAPER)
    plt.close(fig)


def crop(path, across):
    """The middle of a render: `across` mm wide and COMPARE_HEIGHT mm tall."""
    with Image.open(path) as image:
        image = image.convert("RGB")
        scale = image.height / FRAME_MM
        w, h = across * scale, COMPARE_HEIGHT * scale
        left, top = (image.width - w) / 2, (image.height - h) / 2
        return image.crop((round(left), round(top), round(left + w), round(top + h)))


def options(stone, group):
    """Every halo option for one stone, at one scale.  Returns the sheet's size in pixels."""
    first = group[0][0]
    columns = len(group)
    cell = 2.55                                   # inches across one column
    left, top, bottom = .55, 1.55, .45            # inches of margin
    row = cell * COMPARE_HEIGHT / COMPARE[0][2]
    width, height = left + columns * cell + .25, top + len(COMPARE) * row + bottom
    fig = plt.figure(figsize=(width, height), facecolor=PAPER)
    fig.text(left / width, 1 - .42 / height, f"{first['carats']} ct pink pear · halo options",
             color=PLUM, fontsize=24, va="top")
    setting = first["setting"]
    margins = sorted({f"{m['center_margin']:.2f}" for _, m in group})
    fig.text(left / width, 1 - .86 / height,
             f"IGI {first['report']} · every option at the same scale · {'–'.join(dict.fromkeys((margins[0], margins[-1])))} mm "
             f"between pear and halo · {setting['rim']:.2f} mm of platinum outside the halo stones",
             color=MUTED, fontsize=10.5, va="top")
    for c, (model, m) in enumerate(group):
        x = (left + c * cell) / width
        own = label(model) != str(model["count"])
        fig.text(x + cell / width / 2, 1 - 1.47 / height, f"{halo(model)} · {label(model)}" if own else halo(model),
                 color=PLUM, fontsize=12 if own else 15, ha="center", va="bottom")
        for r, (view, title, across) in enumerate(COMPARE):
            y = (bottom + (len(COMPARE) - 1 - r) * row) / height
            add_view(fig, crop(RENDERS / f"pear-{model['key']}-{view}.png", across),
                     (x + .02 / width, y + .02 / height, (cell - .04) / width, (row - .04) / height))
            if c == 0:
                fig.text((left - .14) / width, y + row / height / 2, title, color=MUTED, fontsize=11,
                         rotation=90, ha="center", va="center")
        fig.text(x + cell / width / 2, (bottom - .1) / height,
                 f"{m['melee_total_carats']:.2f} ct halo · {m['body_height']:.1f} × {m['body_width']:.1f} mm · "
                 f"{m['metal_mass_g']:.2f} g Pt", color=MUTED, fontsize=8.6, ha="center", va="top")
    sheet = ART / f"pink-pear-{stone}-halo-options.png"
    fig.savefig(sheet, dpi=150, facecolor=PAPER)
    plt.close(fig)
    with Image.open(sheet) as image:                # a lighter copy for the page
        image.convert("RGB").save(sheet.with_suffix(".webp"), quality=88, method=6)
        return list(image.size)


def page_data(everything, sheets):
    """What the page needs to show any built variant, rounded once, here, to what the page prints."""
    stones, variants = {}, []
    for model, m in everything:
        center = m["center"]
        stones[model["stone"]] = dict(
            carats=model["carats"], report=model["report"], report_date=model["report_date"],
            size=[model["length"], model["width"], model["depth"]], clarity=model["clarity"],
            fluorescence=model["fluorescence"], table=center["table_pct"], crown=center["crown_pct"],
            pavilion=center["pavilion_pct"], girdle=round(center["girdle_mm"], 2),
            modelled=round(center["carats_modelled"], 3), sheet=sheets[model["stone"]])
        variants.append(dict(
            id=model["key"], stone=model["stone"], label=label(model), count=model["count"], diameter=model["diameter"],
            halo_carats=round(m["melee_total_carats"], 2), margin=round(m["center_margin"], 2),
            spacing=round(m["melee_spacing"], 2), rim=m["halo_rim"], edge=m["halo_edge"], lean=m["halo_tilt_deg"],
            bow=round(m["halo_bow"], 2),
            body=[round(m[k], 2) for k in ("body_height", "body_width", "overall_depth")],
            beads=m["prongs"], bead=round(m["prong_diameter"], 3), claws=m["claws"],
            claw=round(m["claw_width"], 2),
            # The pear's girdle against the tops of the halo stones: at the flanks, the point and the base.
            step=[round(m[k], 2) for k in ("stone_above_halo", "stone_above_point", "stone_above_base")],
            table=round(m["crown_above_halo"], 2),
            band=[round(m[k], 2) for k in ("halo_band", "halo_band_max")], seat_wall=round(m["seat_wall"], 3),
            back=round(m["back_thickness"], 2), back_gap=round(m["back_gap"], 2), struts=m["struts"],
            inset=[round(m[k], 2) for k in ("back_inset", "back_inset_ends")],
            slant=[round(a) for a in m["gallery_slant_deg"]], windows=m["rear_windows"],
            culet=round(m["culet_cover"], 2), eye_bore=m["eye_bore"], eye_span=round(m["eye_span"], 2),
            volume=round(m["metal_volume_mm3"], 2), grams=round(m["metal_mass_g"], 2)))
    text = json.dumps(dict(stones=stones, variants=variants), separators=(",", ":"))
    (ROOT / "variants.js").write_text(f"// Written by make_plates.py from the built variants.\nwindow.PEAR_VARIANTS = {text};\n")


def main(only=()):
    everything = built()
    names = [model["key"] for model, _ in everything]
    missing = set(only) - set(names)
    assert not missing, f"not rendered yet: {sorted(missing)}"
    for model, m in everything:
        if not only or model["key"] in only:
            web_images(model)
            plate(model, m)
    sheets = {stone: options(stone, [(model, m) for model, m in everything if model["stone"] == stone])
              for stone in dict.fromkeys(model["stone"] for model, _ in everything)}
    page_data(everything, sheets)
    print("plates:", ", ".join(k for k in names if not only or k in only), "· sheets and variants.js cover", len(names))


if __name__ == "__main__":
    main(sys.argv[1:])
