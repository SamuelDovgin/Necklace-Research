"""Bundle four fixed views and measured CAD dimensions for each pendant.

Run after build_blender.py.  Also writes the WebP copies of the views that the page shows.
"""
import json
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from PIL import Image

ROOT = Path(__file__).resolve().parent
ART = ROOT/"assets"
CAD = ROOT/"cad"
MODELS = json.loads((CAD/"layout.json").read_text())
PAPER = "#fcf8f7"
PLUM = "#412633"
MUTED = "#5a5155"
VIEWS = [("front","Front"),("angle","Three-quarter"),("side","Side"),("rear","Back")]


def add_view(fig, path, bounds, caption):
    ax = fig.add_axes(bounds)
    ax.imshow(Image.open(path))
    ax.axis("off")
    cx = bounds[0]+bounds[2]/2
    fig.text(cx,bounds[1]-.021,caption,ha="center",va="top",fontsize=12,
             color=PLUM)


def build(model):
    key=model["key"]
    stem=f"pear-{key}"
    m=json.loads((CAD/f"{stem}-measurements.json").read_text())
    fig=plt.figure(figsize=(15,6.5),facecolor=PAPER)
    fig.text(.036,.913,f"{model['carats']} ct pink pear halo",color=PLUM,fontsize=26)
    center=m["center"]
    fig.text(.036,.857,f"Pt950 · IGI {center['report']} · {center['length']:.2f} × {center['width']:.2f} × "
             f"{center['depth']:.2f} mm · 21 white round melee · Open gallery",color=MUTED,fontsize=12)
    for i,(view,label) in enumerate(VIEWS):
        path=ART/f"{stem}-{view}.png"
        with Image.open(path) as img:
            img.convert("RGB").save(path.with_suffix(".webp"), quality=89, method=6)
        add_view(fig,path,(.028+.238*i,.285,.23,.535),label)
    fig.lines.append(plt.Line2D([.036,.964],[.212,.212],transform=fig.transFigure,color="#dcced3",lw=1))
    details = [
        ("Pendant body",f"{m['body_height']:.2f} × {m['body_width']:.2f} × {m['overall_depth']:.2f} mm"),
        ("White round melee",f"21 × {model['diameter']:.2f} mm"),
        ("Center / adjacent halo gap",f"{m['center_clearance_min']:.2f} / {m['melee_clearance']:.2f} mm"),
        ("Pt950 body",f"{m['metal_volume_mm3']:.1f} mm³ · {m['metal_mass_g']:.2f} g"),
    ]
    for i,(label,value) in enumerate(details):
        x=.036+i*.238
        fig.text(x,.164,label,fontsize=9.5,color=MUTED)
        fig.text(x,.122,value,fontsize=12,color=PLUM)
    fig.text(.036,.056,f"Halo leans {m['halo_tilt_deg']:.0f}° · {m['claws']} claws · {m['prongs']} shared beads · "
             f"back {m['culet_cover']:.2f} mm behind the culet · 2 × {m['eye_bore']:.2f} mm chain eyes · "
             "Blender and JewelCraft, CAD for bench review",fontsize=8.5,color=MUTED)
    fig.savefig(ART/f"{stem}-plate.png",dpi=174,facecolor=PAPER)
    plt.close(fig)


def compare():
    fig=plt.figure(figsize=(12.8,5.8),facecolor=PAPER)
    fig.text(.045,.92,"Pink pear halo · Front and open back",color=PLUM,fontsize=24)
    fig.text(.045,.876,"Both sizes at the same scale",color=MUTED,fontsize=11)
    for i,m in enumerate(MODELS):
        for j,v in enumerate(("front","rear")):
            x=.035+(i*2+j)*.235
            add_view(fig,ART/f"pear-{m['key']}-{v}.png",(x,.24,.225,.57),
                     f"{m['carats']} ct · {'Back' if v=='rear' else 'Front'}")
    note = "21 white melee per pendant  •  Halo leaning 20°  •  Eight-rib open back  •  Two shoulder chain eyes"
    fig.text(.045,.10,note,color=MUTED,fontsize=11)
    fig.savefig(ART/"pink-pear-front-and-back.png",dpi=154,facecolor=PAPER)
    plt.close(fig)


if __name__=="__main__":
    for model in MODELS:
        build(model)
    compare()
