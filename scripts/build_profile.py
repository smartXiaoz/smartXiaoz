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

BANNER_W, BANNER_H = 1280, 356
PORTRAIT_SIZE = 360
PORTRAIT_CX, PORTRAIT_CY, PORTRAIT_R = 1084, 178, 86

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

FLOW_PATHS = [
    "M-40 342C190 294 370 346 580 314S920 264 1100 302S1230 326 1320 298",
    "M-40 364C220 322 420 360 680 334S990 294 1320 322",
    "M-40 322C250 280 440 324 715 294S1020 254 1320 286",
    "M760 -16C860 62 940 18 1030 92S1180 120 1320 68",
]


def banner_svg(data: dict, theme: str, lang: str, portrait_uri: str) -> str:
    p = PALETTES[theme]
    if lang == "zh":
        zh = data["zh"]
        eyebrow = zh["banner"]["eyebrow"]
        main_name = data["chinese_name"]
        sub_name = data["display_name"]
        tagline = zh["tagline"]
        tags = zh["banner"]["tags"]
        title_attr = f"{data['chinese_name']} — {zh['institution_name']}{zh['title']}"
        name_font = SANS_CJK
        name_size = "60"
        sub_offset_x = 104 + int(estimate_text_width(main_name, 60, 4)) + 10
        name_ls = "4"
        tag_font_size = "12.5"
        tag_ls = "0.8"
        eyebrow_ls = "1.6"
        eyebrow_display = eyebrow
        eyebrow_w = estimate_text_width(eyebrow_display, 12.0, 1.4) + 34
    else:
        eyebrow = data["banner"]["eyebrow"]
        main_name = data["display_name"]
        sub_name = data["chinese_name"]
        tagline = data["tagline"]
        tags = [t.upper() for t in data["banner"]["tags"]]
        title_attr = f"{data['display_name']} — {data['title']}"
        name_font = SERIF
        name_size = "62"
        sub_offset_x = 100 + int(estimate_text_width(main_name, 62, -1)) - 28
        name_ls = "-1"
        tag_font_size = "11.5"
        tag_ls = "1.6"
        eyebrow_ls = "1.8"
        eyebrow_display = eyebrow.upper()
        eyebrow_w = estimate_text_width(eyebrow_display, 11.5, 1.55) + 34

    tag_markup = ""
    for index, tag in enumerate(tags):
        sep = (
            f'<tspan fill="{p["accent"]}" letter-spacing="0">&#160;&#160;·&#160;&#160;</tspan>'
            if index < len(tags) - 1
            else ""
        )
        tag_markup += f'<tspan letter-spacing="{tag_ls}">{esc(tag)}</tspan>{sep}'

    flow = "".join(
        f'<path d="{d}" stroke="url(#flow)" stroke-width="{1.35 if index == 0 else 1.0}" '
        f'stroke-linecap="round" opacity="{0.36 - index * 0.075}"/>'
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
        initials = "".join(word[0] for word in data["display_name"].split()[:2]).upper()
        portrait = (
            f'<circle cx="{PORTRAIT_CX}" cy="{PORTRAIT_CY}" r="{PORTRAIT_R}" '
            f'fill="{p["accent2"]}" opacity="0.16"/>'
            f'<text x="{PORTRAIT_CX}" y="{PORTRAIT_CY + 20}" text-anchor="middle" '
            f'font-family="{SANS}" font-size="52" font-weight="600" '
            f'fill="{p["accent"]}">{esc(initials)}</text>'
        )

    sub_name_el = (
        f'<text x="{sub_offset_x}" y="172" fill="{p["tertiary"]}" font-size="25" '
        f'font-weight="500" font-family="{SANS_CJK}" opacity="0.88">{esc(sub_name)}</text>'
    )

    return f'''<svg xmlns="http://www.w3.org/2000/svg" width="{BANNER_W}" height="{BANNER_H}" viewBox="0 0 {BANNER_W} {BANNER_H}" role="img" aria-labelledby="title">
  <title id="title">{esc(title_attr)}</title>
  <defs>
    <linearGradient id="bg" x1="0" y1="0" x2="{BANNER_W}" y2="{BANNER_H}" gradientUnits="userSpaceOnUse">
      <stop stop-color="{p['bg_from']}"/>
      <stop offset="1" stop-color="{p['bg_to']}"/>
    </linearGradient>
    <linearGradient id="accent-line" x1="0" y1="0" x2="{BANNER_W}" y2="0" gradientUnits="userSpaceOnUse">
      <stop stop-color="{p['accent']}"/>
      <stop offset="0.48" stop-color="{p['accent2']}" stop-opacity="0.7"/>
      <stop offset="1" stop-color="{p['accent2']}" stop-opacity="0.08"/>
    </linearGradient>
    <linearGradient id="flow" x1="0" y1="0" x2="{BANNER_W}" y2="0" gradientUnits="userSpaceOnUse">
      <stop stop-color="{p['accent']}" stop-opacity="0.08"/>
      <stop offset="0.45" stop-color="{p['accent']}"/>
      <stop offset="1" stop-color="{p['accent2']}"/>
    </linearGradient>
    <linearGradient id="ring" x1="{PORTRAIT_CX - PORTRAIT_R}" y1="{PORTRAIT_CY - PORTRAIT_R}" x2="{PORTRAIT_CX + PORTRAIT_R}" y2="{PORTRAIT_CY + PORTRAIT_R}" gradientUnits="userSpaceOnUse">
      <stop stop-color="{p['accent']}"/>
      <stop offset="1" stop-color="{p['accent2']}"/>
    </linearGradient>
    <radialGradient id="glow" cx="{PORTRAIT_CX}" cy="{PORTRAIT_CY - 12}" r="360" gradientUnits="userSpaceOnUse">
      <stop stop-color="{p['accent']}" stop-opacity="{p['glow_opacity']}"/>
      <stop offset="1" stop-color="{p['accent']}" stop-opacity="0"/>
    </radialGradient>
    <radialGradient id="glow2" cx="120" cy="40" r="340" gradientUnits="userSpaceOnUse">
      <stop stop-color="{p['accent2']}" stop-opacity="{p['glow2_opacity']}"/>
      <stop offset="1" stop-color="{p['accent2']}" stop-opacity="0"/>
    </radialGradient>
    <pattern id="dots" width="26" height="26" patternUnits="userSpaceOnUse">
      <circle cx="1.2" cy="1.2" r="1.2" fill="{p['dots']}" fill-opacity="{p['dots_opacity']}"/>
    </pattern>
    <clipPath id="frame">
      <rect width="{BANNER_W}" height="{BANNER_H}" rx="18"/>
    </clipPath>
    <clipPath id="portrait-clip">
      <circle cx="{PORTRAIT_CX}" cy="{PORTRAIT_CY}" r="{PORTRAIT_R}"/>
    </clipPath>
  </defs>

  <g clip-path="url(#frame)">
    <rect width="{BANNER_W}" height="{BANNER_H}" fill="url(#bg)"/>
    <rect width="{BANNER_W}" height="{BANNER_H}" fill="url(#dots)"/>
    <ellipse cx="{PORTRAIT_CX}" cy="{PORTRAIT_CY - 12}" rx="370" ry="320" fill="url(#glow)"/>
    <ellipse cx="120" cy="40" rx="340" ry="260" fill="url(#glow2)"/>

    <g fill="none">{flow}</g>

    <circle cx="{PORTRAIT_CX}" cy="{PORTRAIT_CY}" r="{PORTRAIT_R + 22}" fill="none"
            stroke="{p['line']}" stroke-opacity="{p['line_opacity']}" stroke-width="1"
            stroke-dasharray="2 8" stroke-linecap="round"/>
    <circle cx="{PORTRAIT_CX}" cy="{PORTRAIT_CY}" r="{PORTRAIT_R + 10}" fill="none"
            stroke="url(#ring)" stroke-width="1.6" opacity="0.88"/>
    {portrait}

    <g font-family="{SANS_CJK}">
      <rect x="92" y="68" width="{int(round(eyebrow_w))}" height="28" rx="14"
            fill="{p['accent_bg']}" stroke="{p['accent_border']}" stroke-width="1"/>
      <circle cx="107" cy="82" r="3" fill="{p['accent']}"/>
      <text x="118" y="86" fill="{p['accent']}" font-size="{'12' if lang == 'zh' else '11.2'}" font-weight="600"
            letter-spacing="{eyebrow_ls}">{esc(eyebrow_display)}</text>

      <text x="92" y="176" fill="{p['primary']}" font-size="{name_size}" font-weight="600"
            letter-spacing="{name_ls}" font-family="{name_font}">{esc(main_name)}</text>
      {sub_name_el}

      <text x="96" y="218" fill="{p['secondary']}" font-size="18.5"
            font-family="{SANS_CJK}">{esc(tagline)}</text>

      <line x1="96" y1="250" x2="884" y2="250" stroke="{p['line']}"
            stroke-opacity="{p['line_opacity']}"/>

      <text x="96" y="286" fill="{p['tertiary']}" font-size="{tag_font_size}" font-weight="500">{tag_markup}</text>
    </g>

    <rect width="{BANNER_W}" height="3.5" fill="url(#accent-line)" opacity="0.95"/>
  </g>
  <rect x="0.75" y="0.75" width="{BANNER_W - 1.5}" height="{BANNER_H - 1.5}" rx="17.5"
        fill="none" stroke="{p['frame_border']}" stroke-opacity="{p['frame_opacity']}" stroke-width="1.5"/>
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
                fixed_width=114,
                font_family=SANS,
            )
            (BADGES / f"venue-{bid}-{theme}.svg").write_text(svg, encoding="utf-8", newline="\n")
            widths[f"venue-{bid}"] = w

    return widths


# --------------------------------------------------------------------------
# READMEs (English + Chinese)
# --------------------------------------------------------------------------

def build_readme(data: dict, lang: str, badge_widths: dict[str, int]) -> str:
    is_zh = lang == "zh"
    zh = data["zh"]
    institution = data["institution"]

    if is_zh:
        banner_base = "assets/banner-zh"
        highlights_base = "assets/highlights-zh"
        banner_alt = f"{data['chinese_name']} — {zh['institution_name']}{zh['title']}"
        highlights_alt = "个人概览"
        bio = zh["bio"]
        research_title = "研究方向"
        research = zh["research"]
        pub_title = "代表性论文（6 篇）"
        os_title = "开源项目"
        os_col_repo, os_col_desc = "仓库", "简介"
        awards_title = "荣誉与奖励"
        awards_col_year, awards_col_item = "年份", "荣誉 / 奖项"
        awards = zh["awards"]
        service_title = "学术服务"
        patents_text = zh["service"]["patents"]
        reviewing_prefix = zh["service"]["reviewing_prefix"]
        lang_switch = (
            f'<a href="README.md">{picture_tag("assets/badges/lang-en", "English", str(badge_widths["lang-en"]), "30")}</a>'
            f'&nbsp;&nbsp;'
            f'{picture_tag("assets/badges/lang-zh-active", "中文", str(badge_widths["lang-zh-active"]), "30")}'
        )
        footer_left = f'由 <a href="profile.json"><code>profile.json</code></a> 与 <a href="scripts/build_profile.py"><code>scripts/build_profile.py</code></a> 自动生成'
        footer_right = '<a href="README.md">English Version</a>'
        paper_label = "论文"
        code_label = "代码"
        venue_col = "期刊"
        paper_col = "论文信息"
    else:
        banner_base = "assets/banner"
        highlights_base = "assets/highlights"
        banner_alt = f"{data['name']} — {data['title']}, {institution['short_name']}"
        highlights_alt = "Academic Snapshot"
        bio = data["bio"]
        research_title = "Research Interests"
        research = data["research"]
        pub_title = "Selected Publications"
        os_title = "Open Source"
        os_col_repo, os_col_desc = "Repository", "Description"
        awards_title = "Honors & Awards"
        awards_col_year, awards_col_item = "Year", "Honor / Award"
        awards = data["awards"]
        service_title = "Academic Service"
        patents_text = data["service"]["patents"]
        reviewing_prefix = "Reviewer for "
        lang_switch = (
            f'{picture_tag("assets/badges/lang-en-active", "English", str(badge_widths["lang-en-active"]), "30")}'
            f'&nbsp;&nbsp;'
            f'<a href="README_zh.md">{picture_tag("assets/badges/lang-zh", "中文", str(badge_widths["lang-zh"]), "30")}</a>'
        )
        footer_left = 'Generated from <a href="profile.json"><code>profile.json</code></a> by <a href="scripts/build_profile.py"><code>scripts/build_profile.py</code></a>'
        footer_right = '<a href="README_zh.md">中文版本</a>'
        paper_label = "Paper"
        code_label = "Code"
        venue_col = "Venue"
        paper_col = "Publication"

    out: list[str] = [
        "<!-- Generated from profile.json by scripts/build_profile.py. Do not edit by hand. -->",
        "",
        '<p align="center">',
        f'  {picture_tag(banner_base, banner_alt, "100%")}',
        "</p>",
        "",
        '<p align="center">',
        f'  <a href="mailto:{esc(data["email"])}">{picture_tag("assets/badges/btn-email", "Email", str(badge_widths["btn-email"]), "30")}</a>'
        f'&nbsp;&nbsp;'
        f'<a href="{esc(data["github"])}">{picture_tag("assets/badges/btn-github", "GitHub", str(badge_widths["btn-github"]), "30")}</a>'
        f'&nbsp;&nbsp;'
        f'<a href="https://orcid.org/{esc(data["orcid"])}">{picture_tag("assets/badges/btn-orcid", "ORCID", str(badge_widths["btn-orcid"]), "30")}</a>'
        f'&nbsp;&nbsp;&nbsp;&nbsp;|&nbsp;&nbsp;&nbsp;&nbsp;'
        f'{lang_switch}',
        "</p>",
        "",
        '<p align="center">',
        f'  {picture_tag(highlights_base, highlights_alt, "100%")}',
        "</p>",
        "",
    ]

    for paragraph in bio:
        out.extend([paragraph, ""])

    # Research 3-column table
    out.extend([f"## {research_title}", "", "<table>", "  <tr>"])
    for item in research:
        work_line = f"<br><br><sub><code>{esc(item['work'])}</code></sub>" if item.get("work") else ""
        out.append(
            f'    <td width="33.33%" valign="top">'
            f'<strong>{esc(item["title"])}</strong><br><br>'
            f'{esc(item["description"])}{work_line}'
            f'</td>'
        )
    out.extend(["  </tr>", "</table>", ""])

    # Selected Publications table (6 representative papers)
    out.extend([
        f"## {pub_title}",
        "",
        "<table>",
        f'  <thead><tr><th align="center" width="136">{venue_col}</th><th align="left">{paper_col}</th></tr></thead>',
        "  <tbody>",
    ])
    pubs = list(data.get("preprints", [])) + list(data["publications"])
    for idx, item in enumerate(pubs, start=1):
        bid = item["badge_id"]
        authors_html = esc(strip_period(item["authors"]) + ".").replace(
            esc(data.get("display_name", "Shan Zhong")),
            f'<strong>{esc(data.get("display_name", "Shan Zhong"))}</strong>',
        )
        meta_parts = [f'<em>{esc(item["venue"])}</em>']
        if item.get("details"):
            meta_parts.append(esc(item["details"]))
        meta_str = ", ".join(meta_parts)

        links = [f'<a href="{esc(item["paper"])}">{paper_label} ↗</a>']
        if item.get("code"):
            links.append(f'<a href="{esc(item["code"])}">{code_label} ↗</a>')
        links_str = " &nbsp;·&nbsp; ".join(links)

        badge_html = picture_tag(
            f"assets/badges/venue-{bid}",
            item["short_venue"],
            "114",
            "26",
        )
        out.extend([
            "    <tr>",
            f'      <td align="center" valign="middle">{badge_html}<br><sub><code>{idx:02d}</code> · {esc(item["year"])}</sub></td>',
            f'      <td valign="middle">'
            f'<strong>{esc(item["title"])}</strong><br>'
            f'<sub>{authors_html}</sub><br>'
            f'<sub>{meta_str} &nbsp;·&nbsp; {links_str}</sub>'
            f'</td>',
            "    </tr>",
        ])
    out.extend(["  </tbody>", "</table>", ""])

    # Open Source table
    if data.get("open_source"):
        out.extend([
            f"## {os_title}",
            "",
            "<table>",
            f'  <thead><tr><th align="left" width="150">{os_col_repo}</th><th align="left">{os_col_desc}</th></tr></thead>',
            "  <tbody>",
        ])
        for repo in data["open_source"]:
            desc = zh["open_source"].get(repo["name"], repo["description"]) if is_zh else repo["description"]
            out.append(
                f'    <tr>'
                f'<td><a href="{esc(repo["url"])}"><strong><code>{esc(repo["name"])}</code></strong></a></td>'
                f'<td>{esc(desc)}</td>'
                f'</tr>'
            )
        out.extend(["  </tbody>", "</table>", ""])

    # Honors & Awards table
    if awards:
        out.extend([
            f"## {awards_title}",
            "",
            "<table>",
            f'  <thead><tr><th align="center" width="76">{awards_col_year}</th><th align="left">{awards_col_item}</th></tr></thead>',
            "  <tbody>",
        ])
        for award in awards:
            yr = year_of(award)
            out.append(
                f'    <tr>'
                f'<td align="center"><code>{esc(yr)}</code></td>'
                f'<td>{esc(award_body(award))}</td>'
                f'</tr>'
            )
        out.extend(["  </tbody>", "</table>", ""])

    # Academic Service
    service = data.get("service") or {}
    if service.get("patents") or service.get("reviewing"):
        journals = ("、" if is_zh else ", ").join(f"*{name}*" for name in service["reviewing"])
        end_punct = "。" if is_zh else "."
        out.extend([
            f"## {service_title}",
            "",
            f"- **{'发明专利' if is_zh else 'Patents'}**: {patents_text}",
            f"- **{'期刊审稿' if is_zh else 'Reviewing'}**: {reviewing_prefix}{journals}{end_punct}",
            "",
        ])

    out.extend([
        "---",
        "",
        f'<p align="center"><sub>{footer_left} &nbsp;·&nbsp; {footer_right}</sub></p>',
        "",
    ])
    return "\n".join(out)


# --------------------------------------------------------------------------
# Interactive Bilingual Preview HTML
# --------------------------------------------------------------------------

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
        pubs_html.append(
            f'<div class="pub">'
            f'<div class="pub-left"><span class="pill {tone}">{esc(item["short_venue"])}</span>'
            f'<div class="pub-idx">{idx:02d} · {esc(item["year"])}</div></div>'
            f'<div><p class="pub-title">{esc(item["title"])}</p>'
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
