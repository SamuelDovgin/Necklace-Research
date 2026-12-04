# Pink pear halo pendant · front-view design brief

The [full pendant revision](../pear-halo-cad/index.html) adds the sharper top, open gallery, stone seats and December 1 quote review.

## Brief for Codex

Use the [Compare Pendant Prices](https://chatgpt.com/c/6aededba-cc84-83ea-9995-2383c2bab942) design discussion, the [1.04 ct reference](references/1.04-ct-inspiration.jpg), and the [1.51 ct reference](references/1.51-ct-inspiration.jpg) to mock up both versions of the pink pear halo in Blender with JewelCraft. Return a straight-on PNG for each, a common-scale comparison, and editable front-view CAD in millimeters. Preserve the smooth pear shoulders, the visible polished platinum between the pink center and the white melee, and the two shoulder chain attachments. Derive the position of both shared beads for every neighboring pair from the stone coordinates. Keep the view focused on the face and two attachment loops.

The project uses a medium-pink lab-grown pear, one row of white round melee, and the appearance of polished Pt950. The prior [0.15 mm sketch](references/earlier-spacing-sketch.png) informed the clearance revision. With the first spacing assumption, the 1.20 / 1.40 mm melee came within approximately 0.052 / 0.035 mm of its neighbors. The [earlier proposal](references/earlier-spacing-proposal.txt) shrank the melee to 1.10 / 1.30 mm. The [paired-prong proposal](references/paired-prong-proposal.txt) widened the center-to-halo margin and restored the larger sizes. The [JewelCraft discussion screenshot](references/jewelcraft-thread-note.jpg) names the tooling considered at that stage.

Fannie's preliminary quote described 28 and 38 stones respectively, all 1.30 mm. The two new models retain the design discussion's 21-stone target with one melee at the point and ten on each side. Earlier two-tone and double-halo concepts are part of the [repo's research history](../records/sourcing.html#15-separate-later-project-pink-pear-halo-pendant). This brief applies to the pink pear project with one white halo and a single platinum finish.

The reference sheets label the center setting as three-prong. Both face-up images visibly show five claws, with one pair high on the shoulders, a pair low on the sides, and one at the rounded base. The mockup follows the five visible positions. The placement and profile of those center claws, the diameter of the attachment loops, and the rendered stone color are provisional. The pictured 13.0 × 9.5 mm and 14.5 × 10.5 mm body sizes are visual estimates from the references.

## Modeled front dimensions

| Dimension | 1.04 ct | 1.51 ct |
| --- | ---: | ---: |
| IGI center, L × W × D | 8.75 × 5.23 × 3.33 mm | 10.19 × 5.81 × 3.61 mm |
| White round melee | 21 × 1.20 mm | 21 × 1.40 mm |
| Center girdle to nearest melee girdle | 0.350 mm | 0.400 mm |
| Adjacent melee girdle gap | 0.116 mm | 0.114 mm |
| Shared prong heads | 42 × 0.36 mm | 42 × 0.42 mm |
| Prong head overlap onto each adjacent girdle | 0.050 mm | 0.050 mm |
| Closest halo prong to center girdle | 0.261 mm | 0.255 mm |
| Closest halo prong to unrelated melee | 0.595 mm | 0.633 mm |
| Closest halo prong to halo prong | 0.271 mm | 0.269 mm |
| Outer rim allowance | 0.18 mm | 0.18 mm |
| Body H × W | 12.21 × 8.69 mm | 14.15 × 9.77 mm |

Measurements are face-up projections from the DXF geometry. The center girdles are smooth fitted outlines scaled to the reported IGI dimensions. A face-up image or scan of each actual stone would let the jeweler refine the outline. The Blender files show the visual fit with faceted JewelCraft assets and editable metal objects. The jeweler still needs to develop the seats, center-claw construction, gallery and chain connections and verify strength and material weight.

## Files

| | 1.04 ct | 1.51 ct |
| --- | --- | --- |
| Face-up render | [PNG](files/pear-104-front.png) | [PNG](files/pear-151-front.png) |
| Dimensioned drawing | [PNG](files/pear-104-spacing.png) | [PNG](files/pear-151-spacing.png) |
| Editable model | [Blender](files/pear-104.blend) | [Blender](files/pear-151.blend) |
| Plan view by layer | [DXF](files/pear-104.dxf) | [DXF](files/pear-151.dxf) |
| Melee and shared bead coordinates | [CSV](files/pear-104.csv) | [CSV](files/pear-151.csv) |

[Same-scale PNG](files/pear-halo-comparison.png) · [Download package](pear-halo-front.zip)

The DXFs use millimeters and separate layers for the pear, melee, inner and outer shared beads, center claws, rim, and loops. The origin is at the rounded base of the center stone, with +Y toward the tip. The CSV uses that same origin and groups each prong with its two adjacent melee IDs.

## Rebuild

Install Blender 4.5 and [JewelCraft 3.0.1](https://github.com/mrachinskiy/jewelcraft/releases/tag/v3.0.1). This run used Blender 4.5.16 LTS. The first command installs and enables the add-on for the current Blender profile when needed.

```sh
blender --command extension install-file -r user_default -e jewelcraft-3.0.1.zip
python -m pip install numpy scipy shapely ezdxf matplotlib
python layout.py
blender -b --python-exit-code 2 --python blender_front.py
python plates.py
```

`layout.py` fits a symmetric pear and solves a constant chord pitch along its offset curve. It checks the clearances and calculates each paired bead by circle intersection with a 0.05 mm projected contact on each stone. The Blender script creates the round and pear gems with JewelCraft, runs Auto Prongs on the 21 real scene objects, and maps its 42 candidates to the measured positions. It builds the visible bead geometry with JewelCraft's own prong mesh routine. JewelCraft 3.0.1 emits a GPU overlay teardown message when Blender exits in background mode. The add-on operators and render jobs completed successfully.
