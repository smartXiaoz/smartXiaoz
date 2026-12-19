#!/usr/bin/env python3
"""Generate bilingual READMEs, preview.html, and theme-aware SVG assets from profile.json.

`profile.json` is the single source of truth. Edit it, then run:

    python3 scripts/build_profile.py

Outputs:
    README.md                        GitHub profile page (English)
    README_zh.md                     GitHub profile page (Chinese)
    preview.html                     Interactive bilingual local preview
    assets/banner-{light,dark}.svg           English hero banner
    assets/banner-zh-{light,dark}.svg        Chinese hero banner
    assets/highlights-{light,dark}.svg       English snapshot strip
    assets/highlights-zh-{light,dark}.svg    Chinese snapshot strip
    assets/badges/*.svg                      Action, language, and venue pills
    assets/avatar-round.png                  Circular portrait for preview.html

The banner embeds a cropped portrait when Pillow is installed; otherwise it
falls back to a monogram so the build still succeeds.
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
BADGES = ASSETS / "badges"

PORTRAIT_SIZE = 360

HIGHLIGHTS_W, HIGHLIGHTS_H = 1280, 96

PALETTES = {
    "dark": {
        "bg_from": "#0A101D",
        "bg_to": "#121D33",
        "card_bg": "#0F172A",
        "card_border": "#263248",
        "frame_border": "#FFFFFF",
        "frame_opacity": "0.10",
        "primary": "#F4F7FB",
        "secondary": "#A7B5C9",
        "tertiary": "#73839B",
        "accent": "#5EEAD4",
        "accent_bg": "#0F2F31",
        "accent_border": "#2DD4BF",
        "accent2": "#93A8FF",
        "accent2_bg": "#1B2340",
        "accent2_border": "#818CF8",
        "slate_bg": "#1A2436",
        "slate_fg": "#CBD5E1",
        "slate_border": "#334155",
        "line": "#FFFFFF",
        "line_opacity": "0.12",
        "dots": "#FFFFFF",
        "dots_opacity": "0.07",
        "glow_opacity": "0.18",
        "glow2_opacity": "0.12",
        "pill_bg": "#162033",
        "pill_border": "#2C3B54",
        "pill_fg": "#E2E8F0",
        "active_bg": "#0D9488",
        "active_border": "#2DD4BF",
        "active_fg": "#FFFFFF",
    },
    "light": {
        "bg_from": "#FCFEFE",
        "bg_to": "#ECF2F7",
        "card_bg": "#F8FAFC",
        "card_border": "#E2E8F0",
        "frame_border": "#0C1526",
        "frame_opacity": "0.09",
        "primary": "#0C1526",
        "secondary": "#43526A",
        "tertiary": "#68778E",
        "accent": "#0F766E",
        "accent_bg": "#E6F6F4",
        "accent_border": "#99DFD6",
        "accent2": "#4338CA",
        "accent2_bg": "#EEF2FF",
        "accent2_border": "#C7D2FE",
        "slate_bg": "#F1F5F9",
        "slate_fg": "#334155",
        "slate_border": "#CBD5E1",
        "line": "#0C1526",
        "line_opacity": "0.11",
        "dots": "#0C1526",
        "dots_opacity": "0.055",
        "glow_opacity": "0.11",
        "glow2_opacity": "0.08",
        "pill_bg": "#FFFFFF",
        "pill_border": "#D8E1EC",
        "pill_fg": "#1E293B",
        "active_bg": "#0F766E",
        "active_border": "#0F766E",
        "active_fg": "#FFFFFF",
    },
}

# Restrained academic color tiering for venue pills
VENUE_TONES = {
    "tpami": "accent",
    "tie": "accent2",
    "tnnls": "accent2",
    "tsmc": "accent2",
    "inffus": "slate",
    "mssp": "slate",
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
MONO = "'JetBrains Mono','SFMono-Regular',ui-monospace,Menlo,Consolas,monospace"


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
    if year and re.search(rf"[,，\s]{year}\s*$", award):
        return award[: award.rfind(year)].rstrip().rstrip(",，").rstrip()
    return award


def highlight_self(authors: str, data: dict) -> str:
    name = data.get("display_name", "Shan Zhong")
    return authors.replace(name, f"**{name}**")


def estimate_text_width(text: str, font_size: float, letter_spacing: float = 0.0) -> float:
    width = 0.0
    for ch in text:
        if ord(ch) > 127:
            width += font_size * 1.04
        elif ch.isupper():
            width += font_size * 0.68
        elif ch in "il.,:;|!·":
            width += font_size * 0.30
        elif ch in "mwMW":
            width += font_size * 0.88
        else:
            width += font_size * 0.56
        width += letter_spacing
    return width


def picture_tag(base: str, alt: str, width: str | None = None, height: str | None = None) -> str:
    attrs = []
    if width:
        attrs.append(f'width="{width}"')
    if height:
        attrs.append(f'height="{height}"')
    attrs.append(f'alt="{esc(alt)}"')
    attr_str = " ".join(attrs)
    return (
        f'<picture>'
        f'<source media="(prefers-color-scheme: dark)" srcset="{base}-dark.svg">'
        f'<source media="(prefers-color-scheme: light)" srcset="{base}-light.svg">'
        f'<img src="{base}-light.svg" {attr_str}>'
        f'</picture>'
    )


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
    image.save(buffer, "JPEG", quality=88, optimize=True, progressive=True)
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
# SVG Assets: Banners, Highlights Strip, Action / Lang / Venue Badges
# --------------------------------------------------------------------------

def banner_svg(data: dict, theme: str, lang: str, portrait_uri: str) -> str:
    zh, dark = lang == "zh", theme == "dark"
    local = data['zh'] if zh else data
    name = data['chinese_name'] if zh else data['display_name']
    other = data['display_name'] if zh else data['chinese_name']
    position = local['banner']['eyebrow']
    if not zh:
        position = position.upper()
    bg, tint, ink, muted, accent, blue = (
        ('#0b1929', '#10384b', '#f0f7ff', '#c7d8e9', '#5eead4', '#75aaff') if dark else
        ('#f4f9fd', '#d2edf1', '#102743', '#304f68', '#00746e', '#3275cf'))
    # A family of smooth trajectories widens around the portrait.
    paths = []
    for i in range(32):
        d = (f'M -20 {316+i*2} C 305 {372+i*2} 615 {345-i} 806 {231+i*2} '
             f'S 1070 {-104+i*13} 1350 {76+i*8}')
        paths.append(f'<path d="{d}"/>')
    if portrait_uri:
        photo = f'<image x="957" y="57" width="216" height="216" clip-path="url(#photo)" href="{portrait_uri}"/>'
    else:
        initials = ''.join(x[0] for x in data['display_name'].split())
        photo = (f'<text x="1065" y="190" text-anchor="middle" font-size="74" '
                 f'fill="{accent}">{esc(initials)}</text>')
    return f'''<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1280 330" width="1280" height="330">
<title>{esc(name)} · {esc(position)}</title>
<defs>
  <linearGradient id="bg"><stop stop-color="{bg}"/><stop offset=".45" stop-color="{bg}"/><stop offset="1" stop-color="{tint}"/></linearGradient>
  <linearGradient id="flow">
    <stop stop-color="{accent}" stop-opacity="0"/><stop offset=".55" stop-color="{accent}" stop-opacity=".38"/>
    <stop offset="1" stop-color="{blue}" stop-opacity=".65"/>
  </linearGradient>
  <clipPath id="photo"><circle cx="1065" cy="165" r="108"/></clipPath>
</defs>
<rect width="1280" height="330" rx="24" fill="url(#bg)"/>
<g fill="none" stroke="url(#flow)" stroke-width="1.6">{''.join(paths)}</g>
<circle cx="1065" cy="165" r="117" fill="{bg}" stroke="{accent}" stroke-width="1.5"/>
{photo}
<g font-family="Arial, 'PingFang SC', 'Microsoft YaHei', 'Noto Sans CJK SC', sans-serif" xml:space="preserve">
  <path d="M76 77h48" stroke="{accent}" stroke-width="5"/>
  <text x="143" y="85" font-size="24" font-weight="600" letter-spacing="3" fill="{accent}">{esc(position)}</text>
  <text x="72" y="192" font-family="Georgia, 'Times New Roman', 'Noto Serif CJK SC', serif" font-size="96" font-weight="bold" fill="{ink}">{esc(name)}<tspan dx="32" font-size="46" font-weight="normal" fill="{muted}">{esc(other)}</tspan></text>
  <text x="76" y="255" font-size="30" fill="{muted}">{esc(local['tagline'])}</text>
</g>
</svg>
'''


def highlights_svg(data: dict, theme: str, lang: str) -> str:
    p = PALETTES[theme]
    items = data["zh"]["highlights"] if lang == "zh" else data["highlights"]
    n = len(items)
    col_w = HIGHLIGHTS_W / n

    cells = []
    for idx, item in enumerate(items):
        cx = col_w * idx + col_w / 2
        if idx > 0:
            dx = col_w * idx
            cells.append(
                f'<line x1="{dx:.1f}" y1="22" x2="{dx:.1f}" y2="{HIGHLIGHTS_H - 22}" '
                f'stroke="{p["card_border"]}" stroke-width="1"/>'
            )
        label = item["label"].upper() if lang == "en" else item["label"]
        label_ls = "1.6" if lang == "en" else "1.2"
        cells.append(
            f'<text x="{cx:.1f}" y="29" text-anchor="middle" fill="{p["accent"]}" '
            f'font-size="10.5" font-weight="600" letter-spacing="{label_ls}" '
            f'font-family="{SANS_CJK}">{esc(label)}</text>'
            f'<text x="{cx:.1f}" y="56" text-anchor="middle" fill="{p["primary"]}" '
            f'font-size="19" font-weight="650" font-family="{SANS_CJK}">{esc(item["value"])}</text>'
            f'<text x="{cx:.1f}" y="76" text-anchor="middle" fill="{p["tertiary"]}" '
            f'font-size="11.5" font-family="{SANS_CJK}">{esc(item["sub"])}</text>'
        )

    title = "Academic Snapshot" if lang == "en" else "个人概览"
    return f'''<svg xmlns="http://www.w3.org/2000/svg" width="{HIGHLIGHTS_W}" height="{HIGHLIGHTS_H}" viewBox="0 0 {HIGHLIGHTS_W} {HIGHLIGHTS_H}" role="img" aria-label="{esc(title)}">
  <rect x="0.75" y="0.75" width="{HIGHLIGHTS_W - 1.5}" height="{HIGHLIGHTS_H - 1.5}" rx="12"
        fill="{p['card_bg']}" stroke="{p['card_border']}" stroke-width="1.2"/>
  {"".join(cells)}
</svg>
'''


def pill_svg(
    label: str,
    theme: str,
    *,
    tone: str = "neutral",
    height: int = 28,
    font_size: float = 12.0,
    pad_x: int = 14,
    fixed_width: int | None = None,
    dot: bool = False,
    bold: bool = True,
    font_family: str | None = None,
) -> tuple[str, int]:
    p = PALETTES[theme]
    if tone == "active":
        bg, border, fg = p["active_bg"], p["active_border"], p["active_fg"]
    elif tone == "accent":
        bg, border, fg = p["accent_bg"], p["accent_border"], p["accent"]
    elif tone == "accent2":
        bg, border, fg = p["accent2_bg"], p["accent2_border"], p["accent2"]
    elif tone == "slate":
        bg, border, fg = p["slate_bg"], p["slate_border"], p["slate_fg"]
    else:
        bg, border, fg = p["pill_bg"], p["pill_border"], p["pill_fg"]

    dot_space = 11 if dot else 0
    w = fixed_width or int(round(estimate_text_width(label, font_size, 0.25) + pad_x * 2 + dot_space))
    rx = height / 2
    ty = height / 2 + font_size * 0.35
    fw = "600" if bold else "500"
    ff = font_family or SANS_CJK
    if dot:
        text_w = estimate_text_width(label, font_size, 0.25)
        dot_cx = (w - (text_w + dot_space)) / 2 + 3
        tx = dot_cx + 8
        inner = (
            f'<circle cx="{dot_cx:.1f}" cy="{height / 2:.1f}" r="3" fill="{p["accent"]}"/>'
            f'<text x="{tx:.1f}" y="{ty:.1f}" fill="{fg}" font-size="{font_size}" '
            f'font-weight="{fw}" letter-spacing="0.25" font-family="{ff}">{esc(label)}</text>'
        )
    else:
        inner = (
            f'<text x="{w / 2:.1f}" y="{ty:.1f}" text-anchor="middle" fill="{fg}" '
            f'font-size="{font_size}" font-weight="{fw}" letter-spacing="0.25" '
            f'font-family="{ff}">{esc(label)}</text>'
        )

    svg = (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{height}" '
        f'viewBox="0 0 {w} {height}" role="img" aria-label="{esc(label)}">'
        f'<rect x="0.6" y="0.6" width="{w - 1.2:.1f}" height="{height - 1.2:.1f}" '
        f'rx="{rx:.1f}" fill="{bg}" stroke="{border}" stroke-width="1.2"/>'
        f'{inner}</svg>\n'
    )
    return svg, w


def write_badges(data: dict) -> dict[str, int]:
    BADGES.mkdir(parents=True, exist_ok=True)
    widths: dict[str, int] = {}

    action_specs = [
        ("btn-email", "Email", "neutral", False),
        ("btn-github", "GitHub", "neutral", False),
        ("btn-orcid", "ORCID", "neutral", True),
        ("lang-en-active", "English", "active", False),
        ("lang-en", "English", "neutral", False),
        ("lang-zh-active", "中文", "active", False),
        ("lang-zh", "中文", "neutral", False),
    ]
    for bid, label, tone, dot in action_specs:
        for theme in ("light", "dark"):
            svg, w = pill_svg(label, theme, tone=tone, height=30, font_size=12.5, pad_x=15, dot=dot)
            (BADGES / f"{bid}-{theme}.svg").write_text(svg, encoding="utf-8", newline="\n")
            widths[bid] = w

    for pub in data["publications"]:
        bid = pub["badge_id"]
        label = pub["short_venue"]
        tone = VENUE_TONES.get(bid, "slate")
        for theme in ("light", "dark"):
            svg, w = pill_svg(
                label,
                theme,
                tone=tone,
                height=26,
                font_size=11.0,
                fixed_width=122,
                font_family=SANS,
            )
            (BADGES / f"venue-{bid}-{theme}.svg").write_text(svg, encoding="utf-8", newline="\n")
            widths[f"venue-{bid}"] = w

    return widths


# --------------------------------------------------------------------------
# READMEs (English + Chinese)
# --------------------------------------------------------------------------

def build_readme(data: dict, lang: str, badge_widths: dict[str, int]) -> str:
    zh = lang == 'zh'
    local = data['zh'] if zh else data
    banner = 'assets/banner-zh' if zh else 'assets/banner'
    alt = f"{data['name']} · {local['banner']['eyebrow']}"

    def button(key, label, url=None):
        badge = picture_tag(f'assets/badges/{key}', label, str(round(badge_widths[key] * 0.90)), '27')
        return f'<a href="{esc(url)}">{badge}</a>' if url else badge

    nav = [
        button('lang-en', 'English', 'README.md') if zh else button('lang-en-active', 'English'),
        button('lang-zh-active', '中文') if zh else button('lang-zh', '中文', 'README_zh.md'),
        button('btn-email', 'Email', 'mailto:' + data['email']),
        button('btn-orcid', 'ORCID', 'https://orcid.org/' + data['orcid']),
    ]
    out = [
        '<!-- Generated from profile.json by scripts/build_profile.py. Do not edit by hand. -->',
        picture_tag(banner, alt, '100%'),
        f'<p align="center">{" ".join(nav)}</p>',
        *local['bio'],
    ]
    papers = data['publications']
    out.append(f'## 代表性论文（{len(papers)} 篇）' if zh else '## Selected Publications')
    for item in papers:
        label = 'venue-' + item['badge_id']
        badge = picture_tag(f'assets/badges/{label}', item['short_venue'], str(badge_widths[label]), '26')
        author = esc(data['display_name'])
        authors = esc(item['authors']).replace(author, f'<strong>{author}</strong>')
        title = '<strong>' + esc(item['title_zh'] if zh else item['title']) + '</strong>'
        if zh:
            title += f'<br><em>{esc(item["title"])}</em>'
        links = [f'<a href="{esc(item["paper"])}">{"论文" if zh else "Paper"}</a>']
        if item.get('code'):
            links.append(f'<a href="{esc(item["code"])}">{"代码" if zh else "Code"}</a>')
        citation = esc(item['venue'] + ', ' + item['details'])
        out.append(
            f'<p>{badge} &nbsp;<sup><span title="{citation}">{esc(item["year"])}</span>'
            f' &nbsp;·&nbsp; {" &nbsp;·&nbsp; ".join(links)}</sup><br>\n'
            f'{title}<br>\n'
            f'<sub>{authors}</sub></p>'
        )

    out.append('## 研究方向与开源项目' if zh else '## Research & Open Source')
    repos = {repo.get('label', repo['name']): repo['url'] for repo in data['open_source']}
    for topic in local['research']:
        links = []
        for name in topic['work'].split(' · '):
            links.append(f'[{name}]({repos[name]})' if name in repos else name)
        out.append(f"**{topic['title']}** &ensp; {topic['description']}<br>\n"
                   f"<sub>{' · '.join(links)}</sub>")

    out.append('## 荣誉与奖励' if zh else '## Honors & Awards')
    out.append('\n'.join(f'- `{year_of(a)}` &ensp;{award_body(a)}' for a in local['awards']))
    out.append('## 专利与学术服务' if zh else '## Patents & Academic Service')
    out.append(local['service']['patents'])
    journals = [f'*{name}*' for name in data['service']['reviewing']]
    out.append('担任 ' + ' 和 '.join(journals) + ' 的审稿人。' if zh else
               'I review for ' + ' and '.join(journals) + '.')
    return '\n\n'.join(out) + '\n'


PREVIEW_TEMPLATE = Template('''<!doctype html>
<html lang="en" data-lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="color-scheme" content="light dark">
<title>$page_title</title>
<link rel="icon" href="data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 100 100'%3E%3Crect width='100' height='100' rx='24' fill='%230f766e'/%3E%3Ctext x='50' y='68' font-size='52' font-family='Georgia,serif' fill='white' text-anchor='middle'%3E钟%3C/text%3E%3C/svg%3E">
<style>
:root{
  --bg:#fafbfc; --surface:#ffffff; --ink:#0c1526; --muted:#43526a; --faint:#68778e;
  --line:rgba(12,21,38,.10); --accent:#0f766e; --accent-bg:#e6f6f4; --accent-bd:#99dfd6;
  --accent2:#4338ca; --accent2-bg:#eef2ff; --accent2-bd:#c7d2fe;
  --slate-bg:#f1f5f9; --slate-fg:#334155; --slate-bd:#cbd5e1;
  --glow:rgba(15,118,110,.09); --shadow:0 24px 60px -30px rgba(12,21,38,.28);
}
:root[data-theme="dark"]{
  --bg:#070b13; --surface:#0f172a; --ink:#f1f5f9; --muted:#a3b2c7; --faint:#73839b;
  --line:rgba(255,255,255,.10); --accent:#5eead4; --accent-bg:#0f2f31; --accent-bd:#2dd4bf;
  --accent2:#93a8ff; --accent2-bg:#1b2340; --accent2-bd:#818cf8;
  --slate-bg:#1a2436; --slate-fg:#cbd5e1; --slate-bd:#334155;
  --glow:rgba(94,234,212,.09); --shadow:0 28px 64px -28px rgba(0,0,0,.75);
}
@media (prefers-color-scheme: dark){
  :root:not([data-theme="light"]){
    --bg:#070b13; --surface:#0f172a; --ink:#f1f5f9; --muted:#a3b2c7; --faint:#73839b;
    --line:rgba(255,255,255,.10); --accent:#5eead4; --accent-bg:#0f2f31; --accent-bd:#2dd4bf;
    --accent2:#93a8ff; --accent2-bg:#1b2340; --accent2-bd:#818cf8;
    --slate-bg:#1a2436; --slate-fg:#cbd5e1; --slate-bd:#334155;
    --glow:rgba(94,234,212,.09); --shadow:0 28px 64px -28px rgba(0,0,0,.75);
  }
}
*{box-sizing:border-box}
body{
  margin:0; background:var(--bg); color:var(--ink);
  font:15.5px/1.72 "Inter",-apple-system,BlinkMacSystemFont,"Segoe UI","PingFang SC","Hiragino Sans GB","Microsoft YaHei",sans-serif;
  -webkit-font-smoothing:antialiased;
  background-image:radial-gradient(960px 520px at 88% -10%, var(--glow), transparent 60%);
  background-repeat:no-repeat;
}
.topbar{
  position:sticky; top:0; z-index:20; backdrop-filter:blur(12px);
  background:color-mix(in srgb, var(--bg) 82%, transparent);
  border-bottom:1px solid var(--line);
}
.topbar-inner{
  width:min(100% - 40px, 920px); margin:0 auto; height:52px;
  display:flex; align-items:center; justify-content:space-between; gap:12px;
}
.topbar-brand{font-size:13px; font-weight:600; color:var(--muted); letter-spacing:.02em}
.controls{display:flex; align-items:center; gap:8px}
.seg{
  display:inline-flex; padding:3px; border:1px solid var(--line); border-radius:999px;
  background:var(--surface);
}
.seg button{
  border:0; background:transparent; color:var(--muted); font:600 12px/1 inherit;
  padding:6px 12px; border-radius:999px; cursor:pointer; transition:.15s;
}
.seg button.active{background:var(--accent); color:#fff}
:root[data-theme="dark"] .seg button.active{color:#052e2b}
@media (prefers-color-scheme: dark){
  :root:not([data-theme="light"]) .seg button.active{color:#052e2b}
}
.wrap{width:min(100% - 40px, 920px); margin:0 auto; padding:48px 0 88px}
.banner-img{width:100%; border-radius:16px; display:block; box-shadow:var(--shadow)}
.banner-dark{display:none}
:root[data-theme="dark"] .banner-light{display:none}
:root[data-theme="dark"] .banner-dark{display:block}
@media (prefers-color-scheme: dark){
  :root:not([data-theme="light"]) .banner-light{display:none}
  :root:not([data-theme="light"]) .banner-dark{display:block}
}
.links{display:flex; flex-wrap:wrap; justify-content:center; gap:10px; margin:22px 0}
.links a{
  padding:7px 16px; border:1px solid var(--line); border-radius:999px;
  background:var(--surface); color:var(--ink); text-decoration:none; font-size:13px; font-weight:500;
  transition:.15s;
}
.links a:hover{border-color:var(--accent); color:var(--accent)}
.stats{
  display:grid; grid-template-columns:repeat(4,1fr); margin:24px 0 36px;
  background:var(--surface); border:1px solid var(--line); border-radius:14px; overflow:hidden;
}
.stat{padding:16px 14px; text-align:center; border-left:1px solid var(--line)}
.stat:first-child{border-left:0}
.stat .k{font-size:10.5px; font-weight:700; letter-spacing:.14em; text-transform:uppercase; color:var(--accent)}
.stat .v{margin-top:4px; font-size:17px; font-weight:700; color:var(--ink)}
.stat .s{margin-top:2px; font-size:11.5px; color:var(--faint)}
.lede p{margin:0 0 14px; font-size:16px; line-height:1.82; color:var(--muted)}
.lede p:first-child{color:var(--ink)}
section{margin-top:54px}
h2{
  display:flex; align-items:center; gap:14px; margin:0 0 22px;
  font-size:12px; font-weight:700; letter-spacing:.18em; text-transform:uppercase; color:var(--faint);
}
h2 b{color:var(--accent); font-family:ui-monospace,monospace}
h2::after{content:""; flex:1; height:1px; background:var(--line)}
.cards{display:grid; grid-template-columns:repeat(3,1fr); gap:14px}
.card{
  background:var(--surface); border:1px solid var(--line); border-radius:14px; padding:20px;
}
.card h3{margin:0 0 8px; font-size:15.5px; font-weight:650}
.card p{margin:0; font-size:13.5px; color:var(--muted); line-height:1.62}
.card .wk{margin-top:12px; font-size:11px; font-family:ui-monospace,monospace; color:var(--faint); letter-spacing:-.01em}
.pubs{display:flex; flex-direction:column; gap:12px}
.pub{
  display:grid; grid-template-columns:126px 1fr; gap:18px; align-items:center;
  background:var(--surface); border:1px solid var(--line); border-radius:14px; padding:18px 20px;
}
.pub-left{text-align:center}
.pill{
  display:inline-flex; align-items:center; justify-content:center; width:114px; height:26px;
  border-radius:999px; font-size:11px; font-weight:650; border:1px solid;
}
.pill.accent{background:var(--accent-bg); border-color:var(--accent-bd); color:var(--accent)}
.pill.accent2{background:var(--accent2-bg); border-color:var(--accent2-bd); color:var(--accent2)}
.pill.slate{background:var(--slate-bg); border-color:var(--slate-bd); color:var(--slate-fg)}
.pub-idx{margin-top:6px; font-size:11.5px; color:var(--faint); font-family:ui-monospace,monospace}
.pub-title{margin:0 0 5px; font-size:15.5px; font-weight:650; line-height:1.45}
.pub-authors{margin:0 0 5px; font-size:13px; color:var(--faint)}
.pub-authors b{color:var(--muted)}
.pub-meta{margin:0; font-size:12.5px; color:var(--muted)}
.pub-meta a{margin-left:12px; color:var(--accent); text-decoration:none; font-weight:500}
.pub-meta a:hover{text-decoration:underline}
.tbl{width:100%; border-collapse:collapse; background:var(--surface); border:1px solid var(--line); border-radius:14px; overflow:hidden}
.tbl td{padding:13px 16px; border-top:1px solid var(--line); font-size:14px; vertical-align:top}
.tbl tr:first-child td{border-top:0}
.tbl td.key{width:146px; font-family:ui-monospace,monospace; font-weight:600; font-size:13px; white-space:nowrap}
.tbl td.yr{width:80px; text-align:center; font-family:ui-monospace,monospace; color:var(--faint); font-size:13px}
.tbl a{color:var(--ink); text-decoration:none}
.tbl a:hover{color:var(--accent)}
.service-list{margin:0; padding-left:20px; color:var(--muted); font-size:14.5px}
.service-list li{margin-bottom:6px}
.service-list b{color:var(--ink)}
footer{margin-top:64px; padding-top:20px; border-top:1px solid var(--line); display:flex; justify-content:space-between; font-size:12.5px; color:var(--faint)}
[data-i18n="zh"]{display:none}
html[data-lang="zh"] [data-i18n="en"]{display:none}
html[data-lang="zh"] [data-i18n="zh"]{display:block}
html[data-lang="zh"] span[data-i18n="zh"], html[data-lang="zh"] a[data-i18n="zh"]{display:inline}
html[data-lang="zh"] span[data-i18n="en"], html[data-lang="zh"] a[data-i18n="en"]{display:none}
@media (max-width:740px){
  .stats{grid-template-columns:repeat(2,1fr)}
  .stat:nth-child(3){border-left:0; border-top:1px solid var(--line)}
  .stat:nth-child(4){border-top:1px solid var(--line)}
  .cards{grid-template-columns:1fr}
  .pub{grid-template-columns:1fr; gap:10px}
  .pub-left{display:flex; align-items:center; gap:10px; text-align:left}
  .pub-idx{margin-top:0}
}
</style>
</head>
<body>
<div class="topbar">
  <div class="topbar-inner">
    <div class="topbar-brand">smartXiaoz · Profile Preview</div>
    <div class="controls">
      <div class="seg" role="group" aria-label="Language">
        <button id="btn-en" class="active" onclick="setLang('en')">EN</button>
        <button id="btn-zh" onclick="setLang('zh')">中文</button>
      </div>
      <div class="seg" role="group" aria-label="Theme">
        <button id="btn-light" onclick="setTheme('light')">Light</button>
        <button id="btn-dark" onclick="setTheme('dark')">Dark</button>
      </div>
    </div>
  </div>
</div>

<main class="wrap">
  <div data-i18n="en">
    <img class="banner-img banner-light" src="assets/banner-light.svg" alt="Shan Zhong">
    <img class="banner-img banner-dark" src="assets/banner-dark.svg" alt="Shan Zhong">
  </div>
  <div data-i18n="zh">
    <img class="banner-img banner-light" src="assets/banner-zh-light.svg" alt="钟山">
    <img class="banner-img banner-dark" src="assets/banner-zh-dark.svg" alt="钟山">
  </div>

  <nav class="links">
    <a href="mailto:$email">Email</a>
    <a href="$github">GitHub</a>
    <a href="https://orcid.org/$orcid">ORCID</a>
  </nav>

  <div data-i18n="en">$content_en</div>
  <div data-i18n="zh">$content_zh</div>

  <footer>
    <span>$footer_left</span>
    <span><a href="$github" style="color:inherit;text-decoration:none">github.com/smartXiaoz</a></span>
  </footer>
</main>
<script>
function setLang(l){
  document.documentElement.setAttribute('data-lang', l);
  document.documentElement.setAttribute('lang', l === 'zh' ? 'zh-CN' : 'en');
  document.getElementById('btn-en').classList.toggle('active', l === 'en');
  document.getElementById('btn-zh').classList.toggle('active', l === 'zh');
}
function setTheme(t){
  document.documentElement.setAttribute('data-theme', t);
  document.getElementById('btn-light').classList.toggle('active', t === 'light');
  document.getElementById('btn-dark').classList.toggle('active', t === 'dark');
}
(function(){
  const prefersDark = window.matchMedia && window.matchMedia('(prefers-color-scheme: dark)').matches;
  setTheme(prefersDark ? 'dark' : 'light');
})();
</script>
</body>
</html>
''')


def build_preview_section(data: dict, lang: str) -> str:
    is_zh = lang == "zh"
    zh = data["zh"]
    highlights = zh["highlights"] if is_zh else data["highlights"]
    bio = zh["bio"] if is_zh else data["bio"]
    research = zh["research"] if is_zh else data["research"]
    awards = zh["awards"] if is_zh else data["awards"]

    stats_html = "".join(
        f'<div class="stat"><div class="k">{esc(h["label"])}</div>'
        f'<div class="v">{esc(h["value"])}</div>'
        f'<div class="s">{esc(h["sub"])}</div></div>'
        for h in highlights
    )
    bio_html = "".join(f"<p>{esc(p)}</p>" for p in bio)
    cards_html = "".join(
        f'<div class="card"><h3>{esc(r["title"])}</h3><p>{esc(r["description"])}</p>'
        f'<div class="wk">{esc(r.get("work", ""))}</div></div>'
        for r in research
    )
    pubs_html = []
    for idx, item in enumerate(data["publications"], start=1):
        tone = VENUE_TONES.get(item["badge_id"], "slate")
        authors = esc(strip_period(item["authors"]) + ".").replace(
            esc(data["display_name"]), f"<b>{esc(data['display_name'])}</b>"
        )
        p_lbl = "论文" if is_zh else "Paper"
        c_lbl = "代码" if is_zh else "Code"
        links = f'<a href="{esc(item["paper"])}">{p_lbl} ↗</a>'
        if item.get("code"):
            links += f'<a href="{esc(item["code"])}">{c_lbl} ↗</a>'
        details = f", {esc(item['details'])}" if item.get("details") else ""
        heading = esc(item["title"])
        if is_zh:
            heading = f'{esc(item["title_zh"])}<br><small>{heading}</small>'
        pubs_html.append(
            f'<div class="pub">'
            f'<div class="pub-left"><span class="pill {tone}">{esc(item["short_venue"])}</span>'
            f'<div class="pub-idx">{idx:02d} · {esc(item["year"])}</div></div>'
            f'<div><p class="pub-title">{heading}</p>'
            f'<p class="pub-authors">{authors}</p>'
            f'<p class="pub-meta"><em>{esc(item["venue"])}</em>{details}{links}</p></div>'
            f'</div>'
        )
    os_rows = "".join(
        f'<tr><td class="key"><a href="{esc(r["url"])}">{esc(r["name"])}</a></td>'
        f'<td>{esc(zh["open_source"].get(r["name"], r["description"]) if is_zh else r["description"])}</td></tr>'
        for r in data["open_source"]
    )
    aw_rows = "".join(
        f'<tr><td class="yr">{esc(year_of(a))}</td><td>{esc(award_body(a))}</td></tr>'
        for a in awards
    )
    journals = ("、" if is_zh else ", ").join(f"<em>{esc(j)}</em>" for j in data["service"]["reviewing"])
    patents = zh["service"]["patents"] if is_zh else data["service"]["patents"]
    rev_line = (zh["service"]["reviewing_prefix"] if is_zh else "Reviewer for ") + journals + ("。" if is_zh else ".")

    return (
        f'<div class="stats">{stats_html}</div>'
        f'<div class="lede">{bio_html}</div>'
        f'<section><h2><b>01</b> {"研究方向" if is_zh else "Research Interests"}</h2><div class="cards">{cards_html}</div></section>'
        f'<section><h2><b>02</b> {"代表性论文（6 篇）" if is_zh else "Selected Publications"}</h2><div class="pubs">{"".join(pubs_html)}</div></section>'
        f'<section><h2><b>03</b> {"开源项目" if is_zh else "Open Source"}</h2><table class="tbl">{os_rows}</table></section>'
        f'<section><h2><b>04</b> {"荣誉与奖励" if is_zh else "Honors & Awards"}</h2><table class="tbl">{aw_rows}</table></section>'
        f'<section><h2><b>05</b> {"学术服务" if is_zh else "Academic Service"}</h2>'
        f'<ul class="service-list"><li><b>{"发明专利" if is_zh else "Patents"}:</b> {esc(patents)}</li>'
        f'<li><b>{"期刊审稿" if is_zh else "Reviewing"}:</b> {rev_line}</li></ul></section>'
    )


def build_preview(data: dict) -> str:
    return PREVIEW_TEMPLATE.substitute(
        page_title=f"{data['name']} · {data['institution']['short_name']}",
        email=esc(data["email"]),
        github=esc(data["github"]),
        orcid=esc(data["orcid"]),
        content_en=build_preview_section(data, "en"),
        content_zh=build_preview_section(data, "zh"),
        footer_left=f"{esc(data['title'])} · {esc(data['institution']['name'])}",
    )


def main() -> None:
    data = load_data()
    ASSETS.mkdir(exist_ok=True)
    portrait_uri, _ = prepare_portrait(data)

    for theme in ("light", "dark"):
        (ASSETS / f"banner-{theme}.svg").write_text(
            banner_svg(data, theme, "en", portrait_uri), encoding="utf-8", newline="\n"
        )
        (ASSETS / f"banner-zh-{theme}.svg").write_text(
            banner_svg(data, theme, "zh", portrait_uri), encoding="utf-8", newline="\n"
        )
        (ASSETS / f"highlights-{theme}.svg").write_text(
            highlights_svg(data, theme, "en"), encoding="utf-8", newline="\n"
        )
        (ASSETS / f"highlights-zh-{theme}.svg").write_text(
            highlights_svg(data, theme, "zh"), encoding="utf-8", newline="\n"
        )

    badge_widths = write_badges(data)

    (ROOT / "README.md").write_text(
        build_readme(data, "en", badge_widths), encoding="utf-8", newline="\n"
    )
    (ROOT / "README_zh.md").write_text(
        build_readme(data, "zh", badge_widths), encoding="utf-8", newline="\n"
    )
    (ROOT / "preview.html").write_text(
        build_preview(data), encoding="utf-8", newline="\n"
    )
    print("Generated README.md, README_zh.md, preview.html, banners, highlights, and badges.")


if __name__ == "__main__":
    main()
