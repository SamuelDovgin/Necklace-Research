#!/usr/bin/env python3
"""Project the preserved standalone ChatGPT HTML into the Necklace Research home."""
from __future__ import annotations

import argparse
import base64
import hashlib
import re
from pathlib import Path
from urllib.parse import unquote_to_bytes

ROOT = Path(__file__).resolve().parents[1]
TOPIC = ROOT / "research/pink-pear"
SOURCE = ROOT / (
    "research/source_docs/2026-11-13/pink-pear/"
    "pink_pear_diamond_research_with_favicon.html"
)
MEDIA = re.compile(r'data:image/(png|jpeg|svg\+xml)(;base64)?,([^"\s]+)')
START = "<!-- BEGIN IMPORTED SUPPLIER RESEARCH -->"
END = "<!-- END IMPORTED SUPPLIER RESEARCH -->"


def original_parts(source):
    (css,) = re.findall(r"<style>(.*?)</style>", source, flags=re.S)
    _, main_tag, content = source.partition("<main>")
    body, main_close, after = content.partition("</main>")
    if not main_tag or not main_close:
        raise ValueError("Expected one original supplier research main")
    overlays = after.partition("<script>")[0]
    scripts = re.findall(r"<script>(.*?)</script>", after, flags=re.S)
    if len(scripts) != 2:
        raise ValueError("Expected the source lightbox and retail filter scripts")
    return css, body + overlays, scripts


def project():
    source = SOURCE.read_text(encoding="utf-8")
    css, content, scripts = original_parts(source)
    files = {}

    def asset(match):
        media, encoding, value = match.groups()
        data = base64.b64decode(value, validate=True) if encoding else unquote_to_bytes(value)
        extension = {"png": "png", "jpeg": "jpg", "svg+xml": "svg"}[media]
        name = "pink-pear.svg" if media == "svg+xml" else f"{hashlib.sha256(data).hexdigest()[:14]}.{extension}"
        path = TOPIC / "assets" / name
        files[path] = data
        return path.relative_to(ROOT).as_posix()

    icon = next((match for match in MEDIA.finditer(source) if match.group(1) == "svg+xml"), None)
    if not icon:
        raise ValueError("Expected the archived pink pear favicon")
    asset(icon)
    content = MEDIA.sub(asset, content)
    for index, match in reversed(list(enumerate(re.finditer(r"<svg\b.*?</svg>", content, re.S), 1))):
        svg = match.group()
        if 'id="grad"' in svg:
            renamed = svg.replace('id="grad"', f'id="pink-pear-grad-{index}"')
            renamed = renamed.replace("url(#grad)", f"url(#pink-pear-grad-{index})")
            content = content[:match.start()] + renamed + content[match.end():]
    content = re.sub(r'<img\b(?![^>]*\bloading=)', '<img loading="lazy" decoding="async"', content)
    content, count = re.subn(
        r'<section>(\s*(?:<span class="eyebrow">AT A GLANCE</span>\s*)?<h2>Five Alibaba options</h2>)',
        r'<section id="alibaba-options">\1', content, count=1,
    )
    if count != 1:
        raise ValueError("Missing Alibaba section in the snapshot")
    content = re.sub(r"(<table\b.*?</table>)",
                     r'<div class="archive-table-scroll" role="region" aria-label="Listing comparison" tabindex="0">\1</div>',
                     content, flags=re.S)
    content = re.sub(r'(?=<(?:section|article|figure)\b)', '\n', content)
    content = "\n".join(line.rstrip() for line in content.splitlines())

    home = ROOT / "index.html"
    head, _, rest = home.read_text(encoding="utf-8").partition(START)
    _, _, tail = rest.partition(END)
    if not head or not tail:
        raise ValueError("Missing the homepage import markers")
    files[home] = f"{head}{START}\n{content.strip()}\n{END}{tail}".encode()
    css = css.replace(":root", ":scope")
    files[TOPIC / "supplier-archive.css"] = ("/* Imported by scripts/import-pink-pear-research.py. */\n"
                                             f"@scope (.supplier-archive) {{\n{css.strip()}\n}}\n").encode()
    files[TOPIC / "supplier-archive.js"] = ("/* Imported by scripts/import-pink-pear-research.py. */\n"
                                            + "\n\n".join(s.strip() for s in scripts) + "\n").encode()
    return files


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--check", action="store_true", help="Check the homepage and assets without changing them")
    args = parser.parse_args()
    stale = []
    for path, data in project().items():
        if args.check:
            if not path.is_file() or path.read_bytes() != data:
                stale.append(path.relative_to(ROOT).as_posix())
        else:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(data)
    if stale:
        parser.exit(1, "Supplier import is stale: " + ", ".join(stale) + "\n")


if __name__ == "__main__":
    main()
