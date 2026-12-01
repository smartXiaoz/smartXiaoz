#!/usr/bin/env python3
"""Generate README.md, preview.html and theme-aware banner assets from profile.json.

`profile.json` is the single source of truth. Edit it, then run:

    python scripts/build_profile.py

Outputs:
    README.md               GitHub profile page
    preview.html            Standalone local preview
    assets/banner-light.svg Hero banner for light theme
    assets/banner-dark.svg  Hero banner for dark theme
    assets/avatar-round.png Circular portrait used by the preview page

The banner embeds a cropped portrait when Pillow is installed; otherwise it
falls back to a monogram so the build still succeeds. Pillow is installed in
CI (see .github/workflows/update-profile.yml), so the CI result always has the
portrait.
"""

from __future__ import annotations

import base64
import html
import io
import json
import re
from pathlib import Path
from string import Template

ROOT = Path(__file__).resolve().parents[1]
DATA_PATH = ROOT / "profile.json"
ASSETS = ROOT / "assets"

BANNER_W, BANNER_H = 1280, 340
PORTRAIT_SIZE = 360
PORTRAIT_CX, PORTRAIT_CY, PORTRAIT_R = 1092, 170, 82

PALETTES = {
    "dark": {
        "bg_from": "#070C15",
        "bg_to": "#111C30",
        "primary": "#F4F7FB",
        "secondary": "#A7B5C9",
        "tertiary": "#6C7B91",
        "accent": "#5EEAD4",
        "accent2": "#94A6FF",
        "line": "#FFFFFF",
        "line_opacity": "0.12",
        "dots": "#FFFFFF",
        "dots_opacity": "0.085",
        "glow_opacity": "0.16",
    },
    "light": {
        "bg_from": "#FCFDFC",
        "bg_to": "#EDF2F6",
        "primary": "#0C1526",
        "secondary": "#44526A",
        "tertiary": "#6E7C92",
        "accent": "#0D9488",
        "accent2": "#4F46E5",
        "line": "#0C1526",
        "line_opacity": "0.14",
        "dots": "#0C1526",
        "dots_opacity": "0.06",
        "glow_opacity": "0.10",
    },
}

SERIF = "'Iowan Old Style','Palatino Linotype',Palatino,Georgia,'Times New Roman',serif"
SANS = (
    "'Inter','SF Pro Text',-apple-system,'Segoe UI',Roboto,'Helvetica Neue',"
    "Arial,'Noto Sans',sans-serif"
)
SANS_CJK = (
    "'Inter','SF Pro Text',-apple-system,'Segoe UI','PingFang SC',"
    "'Hiragino Sans GB','Microsoft YaHei','Noto Sans CJK SC',Roboto,Arial,sans-serif"
)


def load_data() -> dict:
    with DATA_PATH.open("r", encoding="utf-8") as handle:
        return json.load(handle)


def esc(value: str) -> str:
    return html.escape(value, quote=True)


def strip_period(text: str) -> str:
    return text.rstrip().rstrip(".")


def year_of(text: str) -> str:
    match = re.findall(r"(?:19|20)\d{2}", text or "")
    return match[-1] if match else ""


def award_body(award: str) -> str:
    """Drop the trailing year so it is not repeated next to the year column."""
    year = year_of(award)
    if year and re.search(rf"[,\s]{year}\s*$", award):
        return award[: award.rfind(year)].rstrip().rstrip(",").rstrip()
    return award


def highlight_self(authors: str, data: dict) -> str:
    name = data.get("display_name", "Shan Zhong")
    return authors.replace(name, f"**{name}**")


# --------------------------------------------------------------------------
# Portrait handling
# --------------------------------------------------------------------------

def prepare_portrait(data: dict) -> tuple[str, str]:
    """Return (data_uri_for_svg, relative_path_for_html)."""
    source = ROOT / data.get("avatar", "assets/avatar.png")
    fallback = data.get("avatar", "assets/avatar.png")
    try:
        from PIL import Image, ImageDraw
    except ImportError:  # pragma: no cover - optional dependency
        return "", fallback

    image = Image.open(source).convert("RGB")
    side = min(image.size)
    left = (image.width - side) // 2
    top = (image.height - side) // 2
    image = image.crop((left, top, left + side, top + side))
    image = image.resize((PORTRAIT_SIZE, PORTRAIT_SIZE), Image.LANCZOS)

    buffer = io.BytesIO()
    image.save(buffer, "JPEG", quality=86, optimize=True, progressive=True)
    data_uri = "data:image/jpeg;base64," + base64.b64encode(buffer.getvalue()).decode("ascii")

    mask = Image.new("L", (PORTRAIT_SIZE * 4, PORTRAIT_SIZE * 4), 0)
    ImageDraw.Draw(mask).ellipse(
        (0, 0, PORTRAIT_SIZE * 4 - 1, PORTRAIT_SIZE * 4 - 1), fill=255
    )
    mask = mask.resize((PORTRAIT_SIZE, PORTRAIT_SIZE), Image.LANCZOS)

    rounded = image.convert("RGBA")
    rounded.putalpha(mask)
    ASSETS.mkdir(exist_ok=True)
    rounded.save(ASSETS / "avatar-round.png", optimize=True)
    return data_uri, "assets/avatar-round.png"


# --------------------------------------------------------------------------
# Banner
# --------------------------------------------------------------------------

FLOW_PATHS = [
    "M-40 336C170 292 360 340 560 312S900 268 1092 302S1220 322 1320 300",
    "M-40 356C200 318 400 352 660 330S980 296 1320 322",
    "M-40 318C240 282 430 322 700 296S1010 258 1320 288",
]


def banner_svg(data: dict, theme: str, portrait_uri: str) -> str:
    p = PALETTES[theme]
    banner = data.get("banner", {})
    name = data.get("display_name") or data["name"]
    chinese = data.get("chinese_name", "")
    tagline = data.get("tagline", "")
    eyebrow = banner.get("eyebrow") or f"{data['title']} · {data['institution']['short_name']}"
    tags = banner.get("tags") or []

    tagline_line = f"{chinese} · {tagline}" if chinese else tagline
    tag_markup = ""
    for index, tag in enumerate(tags):
        separator = (
            f'<tspan fill="{p["accent"]}" letter-spacing="0">&#160;&#160;·&#160;&#160;</tspan>'
            if index < len(tags) - 1
            else ""
        )
        tag_markup += (
            f'<tspan letter-spacing="1.7">{esc(tag.upper())}</tspan>{separator}'
        )

    flow = "".join(
        f'<path d="{d}" stroke="url(#flow)" stroke-width="1.2" '
        f'stroke-linecap="round" opacity="{0.34 - index * 0.08}"/>'
        for index, d in enumerate(FLOW_PATHS)
    )

    if portrait_uri:
        portrait = (
            f'<image href="{portrait_uri}" x="{PORTRAIT_CX - PORTRAIT_R}" '
            f'y="{PORTRAIT_CY - PORTRAIT_R}" width="{PORTRAIT_R * 2}" '
            f'height="{PORTRAIT_R * 2}" preserveAspectRatio="xMidYMid slice" '
            'clip-path="url(#portrait-clip)"/>'
        )
    else:
        initials = "".join(word[0] for word in name.split()[:2]).upper()
        portrait = (
            f'<circle cx="{PORTRAIT_CX}" cy="{PORTRAIT_CY}" r="{PORTRAIT_R}" '
            f'fill="{p["accent2"]}" opacity="0.16"/>'
            f'<text x="{PORTRAIT_CX}" y="{PORTRAIT_CY + 22}" text-anchor="middle" '
            f'font-family="{SANS}" font-size="52" font-weight="600" '
            f'fill="{p["accent"]}">{esc(initials)}</text>'
        )

    title = f"{name} — {data['title']}"

    return f'''<svg xmlns="http://www.w3.org/2000/svg" width="{BANNER_W}" height="{BANNER_H}" viewBox="0 0 {BANNER_W} {BANNER_H}" role="img" aria-labelledby="title">
  <title id="title">{esc(title)}</title>
  <defs>
    <linearGradient id="bg" x1="0" y1="0" x2="{BANNER_W}" y2="{BANNER_H}" gradientUnits="userSpaceOnUse">
      <stop stop-color="{p['bg_from']}"/>
      <stop offset="1" stop-color="{p['bg_to']}"/>
    </linearGradient>
    <linearGradient id="accent-line" x1="0" y1="0" x2="{BANNER_W}" y2="0" gradientUnits="userSpaceOnUse">
      <stop stop-color="{p['accent']}"/>
      <stop offset="0.55" stop-color="{p['accent2']}" stop-opacity="0.5"/>
      <stop offset="1" stop-color="{p['accent2']}" stop-opacity="0"/>
    </linearGradient>
    <linearGradient id="flow" x1="0" y1="0" x2="{BANNER_W}" y2="0" gradientUnits="userSpaceOnUse">
      <stop stop-color="{p['accent']}" stop-opacity="0.1"/>
      <stop offset="0.45" stop-color="{p['accent']}"/>
      <stop offset="1" stop-color="{p['accent2']}"/>
    </linearGradient>
    <linearGradient id="ring" x1="1010" y1="88" x2="1174" y2="252" gradientUnits="userSpaceOnUse">
      <stop stop-color="{p['accent']}"/>
      <stop offset="1" stop-color="{p['accent2']}"/>
    </linearGradient>
    <radialGradient id="glow" cx="{PORTRAIT_CX}" cy="{PORTRAIT_CY - 20}" r="330" gradientUnits="userSpaceOnUse">
      <stop stop-color="{p['accent']}" stop-opacity="{p['glow_opacity']}"/>
      <stop offset="1" stop-color="{p['accent']}" stop-opacity="0"/>
    </radialGradient>
    <pattern id="dots" width="26" height="26" patternUnits="userSpaceOnUse">
      <circle cx="1.2" cy="1.2" r="1.2" fill="{p['dots']}" fill-opacity="{p['dots_opacity']}"/>
    </pattern>
    <clipPath id="portrait-clip">
      <circle cx="{PORTRAIT_CX}" cy="{PORTRAIT_CY}" r="{PORTRAIT_R}"/>
    </clipPath>
  </defs>

  <rect width="{BANNER_W}" height="{BANNER_H}" fill="url(#bg)"/>
  <rect width="{BANNER_W}" height="{BANNER_H}" fill="url(#dots)"/>
  <ellipse cx="{PORTRAIT_CX}" cy="{PORTRAIT_CY - 20}" rx="340" ry="300" fill="url(#glow)"/>

  <g fill="none">{flow}</g>

  <circle cx="{PORTRAIT_CX}" cy="{PORTRAIT_CY}" r="{PORTRAIT_R + 14}" fill="none"
          stroke="{p['line']}" stroke-opacity="{p['line_opacity']}" stroke-width="1"
          stroke-dasharray="1.5 7" stroke-linecap="round"/>
  <circle cx="{PORTRAIT_CX}" cy="{PORTRAIT_CY}" r="{PORTRAIT_R + 5}" fill="none"
          stroke="url(#ring)" stroke-width="1.4" opacity="0.85"/>
  {portrait}

  <g font-family="{SANS}">
    <text x="104" y="92" fill="{p['accent']}" font-size="12.5" font-weight="600"
          letter-spacing="3.4">{esc(eyebrow.upper())}</text>
    <text x="100" y="172" fill="{p['primary']}" font-size="62" font-weight="600"
          letter-spacing="-1" font-family="{SERIF}">{esc(name)}</text>
    <text x="104" y="212" fill="{p['secondary']}" font-size="17.5"
          font-family="{SANS_CJK}">{esc(tagline_line)}</text>
    <line x1="104" y1="240" x2="872" y2="240" stroke="{p['line']}"
          stroke-opacity="{p['line_opacity']}"/>
    <text x="104" y="276" fill="{p['tertiary']}" font-size="12" font-weight="500">{tag_markup}</text>
  </g>

  <rect width="{BANNER_W}" height="3" fill="url(#accent-line)" opacity="0.9"/>
</svg>
'''


# --------------------------------------------------------------------------
# README
# --------------------------------------------------------------------------

def publication_markdown(item: dict, data: dict) -> str:
    authors = highlight_self(strip_period(item["authors"]) + ".", data)
    venue = item["venue"]
    details = item.get("details", "")
    meta = f"*{venue}*" + (f", {details}" if details else "")
    links = [f"[Paper]({item['paper']})"]
    if item.get("code"):
        links.append(f"[Code]({item['code']})")
    return (
        f"**{item['title']}**<br>\n"
        f"   <sub>{authors}</sub><br>\n"
        f"   <sub>{meta} · {' · '.join(links)}</sub>"
    )


def build_readme(data: dict) -> str:
    institution = data["institution"]
    out: list[str] = [
        "<!-- Generated from profile.json by scripts/build_profile.py. Do not edit by hand. -->",
        "",
        "<picture>",
        '  <source media="(prefers-color-scheme: dark)" srcset="assets/banner-dark.svg">',
        '  <source media="(prefers-color-scheme: light)" srcset="assets/banner-light.svg">',
        f'  <img src="assets/banner-light.svg" width="100%" '
        f'alt="{esc(data["name"])} — {esc(data["title"])}, {esc(institution["short_name"])}">',
        "</picture>",
        "",
        '<p align="center">',
        f'  <a href="mailto:{esc(data["email"])}">Email</a>&nbsp;&nbsp;·&nbsp;&nbsp;'
        f'<a href="{esc(data["github"])}">GitHub</a>&nbsp;&nbsp;·&nbsp;&nbsp;'
        f'<a href="https://orcid.org/{esc(data["orcid"])}">ORCID</a>',
        "</p>",
        "",
    ]

    for paragraph in data["bio"]:
        out.extend([paragraph, ""])

    if data.get("research"):
        out.extend(["## Research", ""])
        for item in data["research"]:
            out.append(f"**{item['title']}** — {item['description']}<br>")
            if item.get("work"):
                out.append(f"<sub>{item['work']}</sub>")
            out.append("")

    out.extend(["## Selected Publications", ""])
    ordered: list[str] = []
    for preprint in data.get("preprints", []):
        ordered.append(publication_markdown(preprint, data))
    for publication in data["publications"]:
        ordered.append(publication_markdown(publication, data))
    for index, entry in enumerate(ordered, start=1):
        out.extend([f"{index}. {entry}", ""])

    if data.get("open_source"):
        out.extend(["## Open Source", ""])
        for repo in data["open_source"]:
            out.append(f"- **[{repo['name']}]({repo['url']})** — {repo['description']}")
        out.append("")

    if data.get("awards"):
        out.extend(["## Honors & Awards", ""])
        for award in data["awards"]:
            year = year_of(award)
            lead = f"<sub>**{year}**</sub>&ensp;" if year else ""
            out.append(f"- {lead}{award_body(award)}")
        out.append("")

    service = data.get("service") or {}
    if service.get("patents") or service.get("reviewing"):
        out.extend(["## Academic Service", ""])
        if service.get("patents"):
            out.extend([service["patents"], ""])
        if service.get("reviewing"):
            journals = ", ".join(f"*{name}*" for name in service["reviewing"])
            out.extend([f"Reviewer for {journals}.", ""])

    out.extend(
        [
            "---",
            "",
            "<sub>Profile generated from "
            "[`profile.json`](profile.json) by "
            "[`scripts/build_profile.py`](scripts/build_profile.py).</sub>",
            "",
        ]
    )
    return "\n".join(out)


# --------------------------------------------------------------------------
# Preview page
# --------------------------------------------------------------------------

PREVIEW_TEMPLATE = Template('''<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="color-scheme" content="light dark">
<title>$page_title</title>
<meta name="description" content="$description">
<meta property="og:title" content="$page_title">
<meta property="og:description" content="$description">
<meta property="og:type" content="profile">
<link rel="icon" href="data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 100 100'%3E%3Crect width='100' height='100' rx='24' fill='%230d9488'/%3E%3Ctext x='50' y='68' font-size='52' font-family='Georgia,serif' fill='white' text-anchor='middle'%3E钟%3C/text%3E%3C/svg%3E">
<style>
:root{
  --bg:#fbfbfa; --ink:#0b1422; --muted:#4b5a72; --faint:#7b8aa0;
  --line:rgba(11,20,34,.12); --accent:#0d9488; --accent-2:#4f46e5;
  --glow:rgba(13,148,136,.10); --chip:rgba(255,255,255,.65);
  --shadow:0 30px 60px -32px rgba(11,20,34,.45);
}
@media (prefers-color-scheme: dark){
  :root{
    --bg:#070b12; --ink:#eef2f8; --muted:#9fadc2; --faint:#6f7e93;
    --line:rgba(255,255,255,.12); --accent:#5eead4; --accent-2:#9aa8ff;
    --glow:rgba(94,234,212,.08); --chip:rgba(255,255,255,.03);
    --shadow:0 30px 60px -32px rgba(0,0,0,.8);
  }
}
*{box-sizing:border-box}
html{scroll-behavior:smooth}
body{
  margin:0; background:var(--bg); color:var(--ink);
  font:16px/1.7 ui-sans-serif,-apple-system,BlinkMacSystemFont,"Segoe UI",
       "PingFang SC","Hiragino Sans GB","Microsoft YaHei",Roboto,Helvetica,Arial,sans-serif;
  -webkit-font-smoothing:antialiased; text-rendering:optimizeLegibility;
  background-image:
    radial-gradient(900px 520px at 92% -12%, var(--glow), transparent 62%),
    radial-gradient(720px 460px at -12% 4%, var(--glow), transparent 60%);
  background-repeat:no-repeat;
}
::selection{background:var(--accent); color:var(--bg)}
.wrap{width:min(100% - 48px,860px); margin:0 auto; padding:76px 0 96px}
.hero{display:flex; align-items:center; justify-content:space-between; gap:52px}
.eyebrow{margin:0 0 20px; font-size:11.5px; font-weight:600; letter-spacing:.24em; text-transform:uppercase; color:var(--accent)}
h1{margin:0; font-family:ui-serif,Georgia,"Songti SC","Noto Serif CJK SC",serif; font-size:clamp(38px,6.4vw,58px); font-weight:600; line-height:1.04; letter-spacing:-.022em}
h1 span{font-size:.58em; font-weight:500; color:var(--muted); margin-left:.3em; letter-spacing:.06em}
.tagline{margin:18px 0 0; max-width:34em; font-size:17.5px; line-height:1.65; color:var(--muted)}
.links{display:flex; flex-wrap:wrap; gap:10px; margin-top:30px}
.links a{display:inline-flex; align-items:center; padding:8px 17px; border:1px solid var(--line); border-radius:999px; color:var(--ink); text-decoration:none; font-size:13.5px; letter-spacing:.01em; transition:color .18s,border-color .18s,background .18s}
.links a:hover{border-color:var(--accent); color:var(--accent); background:var(--chip)}
.portrait{flex:none; width:184px; height:184px; padding:7px; border:1px solid var(--line); border-radius:50%; box-shadow:var(--shadow)}
.portrait img{display:block; width:100%; height:100%; border-radius:50%; object-fit:cover}
.lede{margin-top:56px}
.lede p{margin:0 0 18px; font-size:16.5px; line-height:1.8; color:var(--muted)}
.lede p:first-child{color:var(--ink); font-size:17.5px}
section{margin-top:72px}
h2{display:flex; align-items:center; gap:18px; margin:0 0 30px; font-size:11.5px; font-weight:600; letter-spacing:.24em; text-transform:uppercase; color:var(--faint)}
h2::after{content:""; flex:1; height:1px; background:var(--line)}
h2 b{font-weight:600; color:var(--accent); font-variant-numeric:tabular-nums}
.research{display:grid; gap:0}
.research article{padding:20px 0; border-top:1px solid var(--line)}
.research article:first-child{border-top:0; padding-top:0}
.research h3{margin:0 0 6px; font-size:17px; font-weight:600; letter-spacing:-.01em}
.research p{margin:0; font-size:15.5px; color:var(--muted)}
.research .work{margin-top:10px; font-size:12.5px; color:var(--faint); letter-spacing:.02em}
.pubs{list-style:none; margin:0; padding:0; counter-reset:pub}
.pubs li{counter-increment:pub; display:grid; grid-template-columns:58px 1fr; gap:18px; padding:22px 0; border-top:1px solid var(--line)}
.pubs li:first-child{border-top:0; padding-top:0}
.pubs li::before{content:counter(pub,decimal-leading-zero); padding-top:3px; font-family:ui-monospace,SFMono-Regular,Menlo,Consolas,monospace; font-size:12.5px; color:var(--faint); font-variant-numeric:tabular-nums}
.pub-body{min-width:0}
.pub-title{margin:0 0 8px; font-size:16.5px; font-weight:600; line-height:1.5; letter-spacing:-.005em}
.pub-authors{margin:0 0 7px; font-size:13.5px; color:var(--faint)}
.pub-authors b{color:var(--muted); font-weight:600}
.pub-meta{margin:0; font-size:13px; color:var(--muted)}
.pub-meta em{color:var(--ink)}
.pub-meta a{margin-left:16px; color:var(--accent); text-decoration:none; border-bottom:1px solid color-mix(in srgb, var(--accent) 40%, transparent)}
.pub-meta a:hover{border-bottom-color:var(--accent)}
.repos{list-style:none; margin:0; padding:0}
.repos li{display:grid; grid-template-columns:150px 1fr; gap:18px; padding:14px 0; border-top:1px solid var(--line); font-size:15px}
.repos li:first-child{border-top:0; padding-top:0}
.repos a{font-weight:600; color:var(--ink); text-decoration:none; font-family:ui-monospace,SFMono-Regular,Menlo,Consolas,monospace; font-size:14px}
.repos a:hover{color:var(--accent)}
.repos span{color:var(--muted)}
.awards{list-style:none; margin:0; padding:0}
.awards li{display:grid; grid-template-columns:64px 1fr; gap:18px; padding:13px 0; border-top:1px solid var(--line); font-size:15px; color:var(--muted)}
.awards li:first-child{border-top:0; padding-top:0}
.awards time{font-family:ui-monospace,SFMono-Regular,Menlo,Consolas,monospace; font-size:13px; color:var(--faint); padding-top:2px}
.service p{margin:0 0 10px; font-size:15.5px; color:var(--muted)}
.service em{color:var(--ink)}
footer{margin-top:88px; padding-top:26px; border-top:1px solid var(--line); font-size:12.5px; color:var(--faint); display:flex; justify-content:space-between; gap:16px; flex-wrap:wrap}
footer a{color:var(--faint)}
@media (max-width:720px){
  .wrap{padding-top:44px}
  .hero{flex-direction:column-reverse; align-items:flex-start; gap:30px}
  .portrait{width:132px; height:132px}
  .pubs li{grid-template-columns:40px 1fr; gap:12px}
  .repos li, .awards li{grid-template-columns:1fr; gap:2px}
  section{margin-top:56px}
}
@media print{
  body{background:#fff; color:#000}
  .wrap{padding:0; width:100%}
  .links, footer{display:none}
  section{break-inside:avoid}
}
</style>
</head>
<body>
<main class="wrap">
  <header class="hero">
    <div>
      <p class="eyebrow">$eyebrow</p>
      <h1>$display_name <span>$chinese_name</span></h1>
      <p class="tagline">$tagline</p>
      <nav class="links">$links</nav>
    </div>
    <div class="portrait"><img src="$avatar" alt="$name"></div>
  </header>

  <div class="lede">$bio</div>

  $sections

  <footer>
    <span>$footer_left</span>
    <span><a href="$github">github.com/smartXiaoz</a></span>
  </footer>
</main>
</body>
</html>
''')


def build_preview(data: dict, avatar_path: str) -> str:
    institution = data["institution"]
    links = [
        f'<a href="mailto:{esc(data["email"])}">Email</a>',
        f'<a href="{esc(data["github"])}">GitHub</a>',
        f'<a href="https://orcid.org/{esc(data["orcid"])}">ORCID</a>',
    ]
    bio = "\n".join(f"<p>{esc(paragraph)}</p>" for paragraph in data["bio"])

    sections: list[str] = []
    section_no = 1

    if data.get("research"):
        items = "\n".join(
            "<article>"
            f"<h3>{esc(item['title'])}</h3>"
            f"<p>{esc(item['description'])}</p>"
            + (f"<p class='work'>{esc(item['work'])}</p>" if item.get("work") else "")
            + "</article>"
            for item in data["research"]
        )
        sections.append(
            f'<section><h2><b>{section_no:02d}</b> Research</h2>'
            f'<div class="research">{items}</div></section>'
        )
        section_no += 1

    publications = list(data.get("preprints", [])) + list(data["publications"])
    pub_items = []
    for item in publications:
        authors_html = esc(strip_period(item["authors"]) + ".").replace(
            esc(data.get("display_name", "Shan Zhong")),
            f'<b>{esc(data.get("display_name", "Shan Zhong"))}</b>',
        )
        links_html = f'<a href="{esc(item["paper"])}">Paper</a>'
        if item.get("code"):
            links_html += f'<a href="{esc(item["code"])}">Code</a>'
        details = item.get("details", "")
        meta = f"<em>{esc(item['venue'])}</em>" + (f", {esc(details)}" if details else "")
        pub_items.append(
            "<li><div class='pub-body'>"
            f'<p class="pub-title">{esc(item["title"])}</p>'
            f'<p class="pub-authors">{authors_html}</p>'
            f'<p class="pub-meta">{meta}{links_html}</p>'
            "</div></li>"
        )
    sections.append(
        f'<section><h2><b>{section_no:02d}</b> Selected Publications</h2>'
        f'<ol class="pubs">{"".join(pub_items)}</ol></section>'
    )
    section_no += 1

    if data.get("open_source"):
        repos = "".join(
            f'<li><a href="{esc(repo["url"])}">{esc(repo["name"])}</a>'
            f'<span>{esc(repo["description"])}</span></li>'
            for repo in data["open_source"]
        )
        sections.append(
            f'<section><h2><b>{section_no:02d}</b> Open Source</h2>'
            f'<ul class="repos">{repos}</ul></section>'
        )
        section_no += 1

    if data.get("awards"):
        awards = "".join(
            f'<li><time>{esc(year_of(award))}</time><span>{esc(award_body(award))}</span></li>'
            for award in data["awards"]
        )
        sections.append(
            f'<section><h2><b>{section_no:02d}</b> Honors &amp; Awards</h2>'
            f'<ul class="awards">{awards}</ul></section>'
        )
        section_no += 1

    service = data.get("service") or {}
    if service.get("patents") or service.get("reviewing"):
        paragraphs = []
        if service.get("patents"):
            paragraphs.append(f"<p>{esc(service['patents'])}</p>")
        if service.get("reviewing"):
            journals = ", ".join(f"<em>{esc(name)}</em>" for name in service["reviewing"])
            paragraphs.append(f"<p>Reviewer for {journals}.</p>")
        sections.append(
            f'<section class="service"><h2><b>{section_no:02d}</b> Academic Service</h2>'
            f'{"".join(paragraphs)}</section>'
        )

    return PREVIEW_TEMPLATE.substitute(
        page_title=f"{data['name']} · {institution['short_name']}",
        description=data.get("tagline", ""),
        name=data["name"],
        display_name=data.get("display_name", data["name"]),
        chinese_name=data.get("chinese_name", ""),
        eyebrow=data.get("banner", {}).get("eyebrow", data["title"]),
        tagline=data.get("tagline", ""),
        links="".join(links),
        avatar=avatar_path,
        bio=bio,
        sections="\n".join(sections),
        footer_left=f"{esc(data['title'])} · {esc(institution['name'])}",
        github=data["github"],
    )


def main() -> None:
    data = load_data()
    ASSETS.mkdir(exist_ok=True)
    portrait_uri, avatar_path = prepare_portrait(data)

    for theme in ("light", "dark"):
        (ASSETS / f"banner-{theme}.svg").write_text(
            banner_svg(data, theme, portrait_uri), encoding="utf-8", newline="\n"
        )

    (ROOT / "README.md").write_text(
        build_readme(data), encoding="utf-8", newline="\n"
    )
    (ROOT / "preview.html").write_text(
        build_preview(data, avatar_path), encoding="utf-8", newline="\n"
    )
    print("Generated README.md, preview.html, banner-light.svg, banner-dark.svg")


if __name__ == "__main__":
    main()
