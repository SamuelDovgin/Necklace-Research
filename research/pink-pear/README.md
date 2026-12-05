# Pink Pear research and HTML history

[Pink Pear project home](../../index.html) · [CAD and quote review](../pear-halo-cad/index.html) · [Jewelry Research Hub](../../hub.html)

## How the original page was made

The four archived downloads identify `chatgpt.com` in their macOS download-origin metadata. The files contain a complete standalone HTML document with inline CSS and JavaScript, gallery links to the original listings, and base64-embedded images for the reference boards. The source page says its five Alibaba galleries came from the listings open in the browser on November 13, 2026. That is a source note from the original file.

The local Codex chat **Find diamond listings by color** provides the edit history for November 27. The user supplied three Rêve listings and the existing file path. Codex added a shortlist above the earlier research, wrote the listing and IGI links, and embedded the original face-up listing photos. This run recorded the 1.54 ct as sold and the other two as listed in stock at the time. The local chat and its edits identify the later shortlist update. The metadata on the November 13 downloads identifies ChatGPT as the origin without identifying the original generating conversation or model.

## Original HTML captures

| Capture | Original HTML | What it preserves |
| --- | --- | --- |
| Nov 13, 3:53 p.m. | [Current top inspiration](../source_docs/2026-11-13/pink-pear/pink_pear_research_current_top_inspiration_2026-11-13.html) | Five Alibaba comparisons and the two leading design boards. |
| Nov 13, 3:59 p.m. | [Retail comparables](../source_docs/2026-11-13/pink-pear/pink_pear_research_with_retail_comparables_2026-11-13.html) | Retail comparisons and the stone-type filter added to the earlier research. |
| Nov 13, 4:06 p.m. | [Corrected main inspiration](../source_docs/2026-11-13/pink-pear/pink_pear_research_with_retail_comparables_UPDATED_MAIN_INSPO_2026-11-13.html) | Corrected pointed and sculpted Design B board and smooth Design A alternate. |
| Nov 27, 10:37 a.m. | [Pink pear color shortlist and research](../source_docs/2026-11-13/pink-pear/pink_pear_diamond_research_with_favicon.html) | The most recent standalone version. Adds the three Rêve picks and their embedded photos. |

Times reflect the local file modification timestamps as observed in Central time. [SHA-256 checksums](../source_docs/2026-11-13/pink-pear/SHA256SUMS) identify the byte-for-byte snapshots.

## Design context through the current CAD

- **Nov 13 supplier and visual research.** The five Alibaba options were Zhengzhou Limo, Guangxi Wuzhou Lanphear, Henan Qishi, Guangzhou Mishang, and Wuzhou Zhanhao. The standalone page contains their gallery and product links, draft RFQ questions, an earlier color board, and 12 retail comparables tagged by center stone. The pointed, scalloped Design B and smoother Design A were visual references. Earlier sketches explored a pink inner halo, a white outer halo, two-tone metal, and a traditional bail.
- **Find IGI Pink Diamonds and Find diamond listings by color.** Graded reference stones and Rêve face-up images helped distinguish Fancy Vivid Pink stones within the same grade. The shortlist is a comparison set. The two later CAD stones are the 1.04 ct IGI LG846655887 and 1.51 ct IGI LG825670063.
- **Research Pendant Design and Find Similar Pendants.** The design discussion explored how single halos are supported from the back, conventional open galleries, two shoulder chain connections, and the visual size difference between smaller and larger pear pendants.
- **Compare Pendant Prices.** The early design set the 21-stone count from inspiration, used the two stone dimensions and symmetric halo placement, then refined the spacing and paired shared prongs. The separate 2.04 ct oval order in that chat remains part of the general research archive.
- **Design Pink Pear Pendants.** The discussion carried forward the 21-stone halo plan, checked wear-size scaling, and reconciled the Dec 1 Tonglin quote and the platinum price context. The quote used 28 and 38 melee. The project decision fixes the count at 21 for each size.
- **Current CAD.** The pointed PT950 build uses 21 × 1.15 mm melee for the 1.04 ct and 21 × 1.35 mm for the 1.51 ct, a halo that leans 30° and bows with the pear, paired shared prongs, two integrated eyes, and a tapered open gallery. The [CAD view and files](../pear-halo-cad/index.html) and [design record](../pear-halo-cad/README.md) describe the verified dimensions, bench review items and re-quote. The front-only iteration is preserved in the [earlier brief](../pear-halo-front/README.md).

The source captures preserve the original evidence and wording. Product prices, grades, and availability cited from those captures relate to the dates of the research. Archive images and listing claims remain reference material. Available project chat excerpts, thread references and attachment labels are stored with the quote inputs in the locally ignored `../pear-halo-cad/private-sources/project-history/` directory.

## How the homepage is maintained

The repository serves buildless HTML on GitHub Pages. Its default `index.html` leads with the active CAD and links to the [broader hub](../../hub.html). It also shows the supplier research directly. The supplied source HTML remains unchanged. [The import script](../../scripts/import-pink-pear-research.py) copies its research sections, extracts embedded images as local files, scopes the original stylesheet, and retains the Design A/B zoom controls and stone-type filter.

After changing an archived source or the import rules, run `python3 scripts/import-pink-pear-research.py` from the repository root. Use `--check` to validate the generated content and assets.
