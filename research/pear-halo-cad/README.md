# Pink pear halo pendant · CAD and quote record

## Current design

Exactly 21 white round melee per pendant is a fixed design requirement. Keep the medium-to-long Fancy Vivid Pink lab-grown pear, one white halo, a visible Pt950 border, and two integrated shoulder eyes. The 1.04 ct uses 21 × 1.20 mm. The 1.51 ct uses 21 × 1.40 mm. The 21 stones sit on an equal-chord, symmetric path with one melee centered at the top. Each neighboring pair shares two beads. Each pendant has five center claws visible in both references, though the illustrative reference captions say three.

Use the [1.04 ct inspiration](assets/inspiration-104.jpg) and [1.51 ct inspiration](assets/inspiration-151.jpg) for the proportions, the pointed top and the open gallery. The eight rear windows and pear-shaped center opening are actual openings. The back is one bowed plate: a pear frame around the pavilion, a rail under the outer wall, and eight ribs between them. One rib sits behind each claw, one behind the top stone, and one behind the middle stone of each flank. Three struts on each side carry the plate up to the halo, and five stays run from the seat ring under the claws to the inner frame. The 21 halo seats are drilled through and countersunk from the back. The shoulder eyes have a 1.25 mm clear bore. The original concept calls for roughly 0.8–1.0 mm cable chain. The quote specifies a 1.20 mm cross chain. The CAD models the pendant and eyes. The end links, chain length, final fit, alloy, and finishing should be specified with the jeweler.

### December 4 rebuild

The CAD was rebuilt from the stones outward. The earlier files had a raised point on the rim, a cage 4.80 / 5.20 mm deep, claws that were not square to the outline, and uneven rear windows.

- **Outlines.** Both girdle outlines are traced from the supplier's face-up photographs of the two stones and scaled to the IGI length and width. The real shoulders are fuller than the pear drawn earlier, by up to 0.42 mm per side on the 1.04 ct and 0.49 mm on the 1.51 ct. That is more than the 0.35 / 0.40 mm halo gap, so the stones would not have dropped into the earlier halo.
- **Center stones.** Each is a plane-cut pear brilliant with the IGI table, crown height, pavilion depth and total depth, and a pointed culet. The girdle thickness follows from those figures: 0.24 mm on both. The pavilion has a steeper tier under the girdle, and its fullness is solved so the model weighs the report weight.
- **Halo.** Every melee leans 20° outward about its own tangent. The rim follows the girdle at a constant offset and closes around the top three stones in one tangent-continuous curve.
- **Claws.** The five claws stand on the outline normals at 80% of the length, at 17%, and at the heel, mirrored left and right. Each rises between two melee, passes the girdle and rests on the crown facets, just below the table.
- **Depth.** The back sits 0.35 mm behind the culet and bows up to meet the halo wall at the point and the base. Depth is now 3.68 / 3.96 mm.
- **Back.** The inner frame is an inward offset of the girdle with an opening 73% of the stone's width. Window areas are 3.3–4.3 mm² on the 1.04 ct and 4.8–6.1 mm² on the 1.51 ct.

`build_solids.py` stops unless the metal is one body, the mesh it writes is watertight, no stone touches the metal, every melee is held by four beads, all five claws bear on the crown, and both chain eyes are clear. Seats are cut 0.012 mm clear of every stone.

The two earlier photos-on-neck studies used the original 12.21 and 14.15 mm heights. For a size photo of this revision use 12.04 and 13.96 mm.

| Size or setup | 1.04 ct | 1.51 ct |
| --- | ---: | ---: |
| IGI report | LG846655887 | LG825670063 |
| Report date | Oct 24, 2026 | Aug 26, 2026 |
| Center L × W × D | 8.75 × 5.23 × 3.33 mm | 10.19 × 5.81 × 3.61 mm |
| Clarity | VS1 | VVS2 |
| Fluorescence | Strong | Slight |
| IGI table / crown / pavilion / total depth | 60% / 13% / 46% / 63.7% | 65% / 12% / 46% / 62.1% |
| Modelled girdle / center weight | 0.24 mm / 1.040 ct | 0.24 mm / 1.510 ct |
| Modelled crown / upper / lower pavilion angle | 33.0° / 54.1° / 37.9° | 34.4° / 56.7° / 37.2° |
| Halo and bead heads | 21 × 1.20 mm / 42 × 0.36 mm | 21 × 1.40 mm / 42 × 0.42 mm |
| Halo lean | 20° | 20° |
| Center / adjacent halo girdle gaps | 0.35 / 0.12 mm | 0.40 / 0.12 mm |
| Center claws, width × reach over the crown | 5 × 0.71 × 0.80 mm | 5 × 0.78 × 0.89 mm |
| Seat ledge under the center girdle | 0.28 mm | 0.31 mm |
| Body H × W × D | 12.04 × 8.52 × 3.68 mm | 13.96 × 9.58 × 3.96 mm |
| Width across both eyes | 8.53 mm | 9.23 mm |
| Culet to back / back plate thickness | 0.35 / 0.50 mm | 0.35 / 0.50 mm |
| Metal-only CAD volume | 46.11 mm³ | 62.49 mm³ |
| Metal-only mass using Pt950Ru at 20.70 g/cm³ | 0.95 g | 1.29 g |

Both supplied reports describe CVD-grown Fancy Vivid Pink pear modified brilliants, with indications of post-growth treatment, Excellent polish and symmetry, and pointed culets. The CAD uses the report dimensions and proportions on the traced outlines. The facet arrangement, the culet position at 37% of the length from the round end, and the pavilion fullness are modelled, not scanned. Claws and beads are drawn as set, so a casting model needs them left upright with setting allowance. Weight is a geometry-based pendant-only scenario using [Johnson Matthey's Pt950Ru density](https://www.johnson-matthey.ch/domains/johnson-matthey_ch/data/free_docs/Platin%20950%20Ru%20Joaillerie%20F%205006%20170523.pdf). The quote lists necklace weights without a chain/pendant breakdown. Confirm alloy, the exact stone scans, actual seat and prong dimensions, minimum sections, attachment link fit, and polished weights before approving tooling.

## December 1 quotation and benchmark

The supplier's sheet is for PT950 necklaces with 1.20 mm cross chains, 40% deposit, and an indicated 7–10 working days after payment and confirmed CAD. Prices are in USD. The header calls the CNY 312/g rate “Gold price.” Ask the supplier how it is applied to PT950.

| Quote line | 1.04 ct | 1.51 ct |
| --- | ---: | ---: |
| Original halo | 28 × 1.30 mm | 38 × 1.30 mm |
| Net necklace weight | 5.00 g | 5.80 g |
| PT950 line | $273.89 | $317.72 |
| All diamonds | $274.52 | $385.81 |
| Setting | $26.08 | $35.31 |
| Labor | $60.00 | $69.23 |
| CAD and wax | $30.00 | $30.00 |
| Total before freight | $664.49 | $838.06 |

The total with $45 DAP shipping is $1,547.55. Effective metal is $54.78/g for both and metal plus general labor averages about $66.75/g. With an indicative Dec 1 rate of [CNY 6.6636 per USD](https://www.exchangerates.org.uk/USD-CNY-spot-exchange-rates-history-2026-09-01.html), the CNY 312/g header corresponds to $46.82/g and the charged rate to about CNY 365/g, about 17% above the header. The original quote does not identify the source of that difference.

The December 1 [Shanghai Gold Exchange market report](https://en.sge.com.cn/data/data_daily_international_new?end_date=2026-12-01&start_date=2026-12-01) lists CNY 323.90/g for Pt99.95, or $48.61/g at that exchange rate. The published [London PM platinum fixing](https://kikinzoku.tr.mufg.jp/ja/data_report/metal_market/metal_market-6831598585150/main/0/link/20261202.pdf) was $1,332.05/troy oz, or $42.83/g. That puts Shanghai about 13.5% higher for this snapshot. Quote-day summaries in the prior chat used different spot snapshots and currency assumptions. [WPIC’s October 2025 analysis](https://platinuminvestment.com/files/perspectives/WPIC_Platinum_Perspectives_October_2025%28ChinaVAT%29_v2.pdf) describes the removal of the 13% import-stage platinum VAT exemption from Nov 1, 2025 and forecast a premium closer to 13%, from a historical average of 3.7%. The exchange snapshot compares near-pure metal. The supplier’s number is a processed PT950 charge, and the quote gives no export VAT or supplier cost breakdown.

The illustrative re-quote uses the $9.23 setting difference for ten additional stones, or $0.923 each. That implies $6.46 / $15.69 setting savings. A separate melee scenario assumes the original 1.30 mm round melee cost $2–3 each and scale with diameter cubed, holding center price, metal and general labor constant. This yields about $624–635 / $787–799 before freight. A further 0.50 g reduction per necklace would be about $33.38 per necklace if the same weight-based metal and labor rates applied. The new pendant-only volume cannot resolve how much of the earlier necklace weight is avoidable. Request the actual 21-stone quote and a pendant-versus-chain weight split.

Source chats [Compare Pendant Prices](https://chatgpt.com/c/6aededba-cc84-83ea-9995-2383c2bab942) and [Design Pink Pear Pendants](https://chatgpt.com/c/6b1208cd-14b0-83ea-9932-3a7a807b338c). The original quote PDF, both report images and pasted follow-ups are in the locally ignored `private-sources/` folder.

## Rebuild

Install JewelCraft 3.0.1 in Blender 4.5 LTS. The geometry environment needs Python 3.11 with NumPy, SciPy, Shapely, ezdxf and manifold3d, plus Matplotlib and Pillow for the sheets. Blender itself needs only JewelCraft.

```sh
python gallery_layout.py   # plan layout, DXFs and CSV
python build_solids.py     # solids, fit checks, STL and measurements
blender --background --python-exit-code 2 --python build_blender.py
python make_plates.py      # WebP views and sheets
```

`gallery_layout.py` holds the stone data and the setting rules. Each girdle outline is stored there as nine radii of a polar cubic spline about a point on the long axis, fitted to the traced photograph. `build_solids.py` holds the levels, the facets and the metal, and writes its meshes to the ignored `cad/build/` folder for Blender. The earlier [front study](../pear-halo-front/README.md) is kept as a record and is no longer needed to build this CAD.

The Blender file holds the stones as JewelCraft gems, the casting body, the same metal split into rail, beads, claws, gallery and eyes, and the seat cutters. The last two collections are switched off. Its Bench notes text lists the measurements. The metal-only STL uses millimeters and is a single closed body. The GLB uses meters and a lighter mesh for web previews. The DXFs carry explicit millimeter units and draw the leaning melee as ellipses. The CSV lists the 21 melee, the 42 shared beads with their neighboring stones, and the five claw roots. The files are intended for technical review before manufacture.
