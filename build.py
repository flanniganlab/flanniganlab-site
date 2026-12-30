#!/usr/bin/env python3
"""Zero-dependency static site compiler for the Flannigan Lab website.

Uses ONLY Python 3 standard-library modules: pathlib, json, html, sys.
Validates data/*.json, checks that all referenced images exist on disk,
enforces descriptive WCAG 2.1 AA alt text, renders initials avatars when
team photos are null, and compiles templates/index.template.html -> index.html.
"""

import html
import json
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parent
DATA_DIR = ROOT / "data"
TEMPLATE_PATH = ROOT / "templates" / "index.template.html"
OUTPUT_PATH = ROOT / "index.html"

MIN_ALT_LENGTH = 10
FORBIDDEN_ALT_VALUES = {
    "image",
    "photo",
    "picture",
    "figure",
    "graphic",
    "cover",
    "video",
    "animation",
    "clip",
    "movie",
    "alt",
    "tbd",
    "todo",
}
FORBIDDEN_ALT_EXTENSIONS = (".jpg", ".jpeg", ".png", ".webp", ".svg", ".mp4", ".mov", ".avi", ".gif")
HONORIFIC_PREFIXES = {"prof.", "prof", "professor", "dr.", "dr"}


class BuildValidationError(Exception):
    """Raised when JSON schema, image asset, or WCAG validation fails."""


def fail(message: str) -> None:
    sys.stderr.write(f"[BUILD ERROR] {message}\n")
    sys.exit(1)


def load_json(filename: str):
    path = DATA_DIR / filename
    if not path.is_file():
        raise BuildValidationError(f"Missing required data file: data/{filename}")
    try:
        text = path.read_text(encoding="utf-8")
        return json.loads(text)
    except json.JSONDecodeError as exc:
        raise BuildValidationError(f"Invalid JSON in data/{filename}: {exc}") from exc


def require_non_empty_str(obj: dict, key: str, context: str) -> str:
    if key not in obj or not isinstance(obj[key], str) or not obj[key].strip():
        raise BuildValidationError(f"{context}: '{key}' must be a non-empty string.")
    return obj[key].strip()


def require_list(obj: dict, key: str, context: str, allow_empty: bool = False) -> list:
    if key not in obj or not isinstance(obj[key], list):
        raise BuildValidationError(f"{context}: '{key}' must be a JSON array.")
    if not allow_empty and len(obj[key]) == 0:
        raise BuildValidationError(f"{context}: '{key}' array must not be empty.")
    return obj[key]


def validate_url(url_value: str, context: str) -> str:
    cleaned = url_value.strip()
    if not (cleaned.startswith("https://") or cleaned.startswith("http://")):
        raise BuildValidationError(f"{context}: URL '{cleaned}' must start with https:// or http://.")
    return cleaned


def validate_image_and_alt(image_rel: str, alt_text, context: str) -> tuple:
    if not isinstance(image_rel, str) or not image_rel.strip():
        raise BuildValidationError(f"{context}: image path must be a non-empty string.")
    rel_clean = image_rel.strip().replace("\\", "/")
    if rel_clean.startswith("/") or ".." in rel_clean.split("/"):
        raise BuildValidationError(f"{context}: image path '{rel_clean}' must be a safe relative path.")
    if not rel_clean.startswith("assets/img/"):
        raise BuildValidationError(
            f"{context}: image path '{rel_clean}' must reside under 'assets/img/' (never raw_input/)."
        )
    disk_path = ROOT / rel_clean
    if not disk_path.is_file():
        raise BuildValidationError(f"{context}: referenced image does not exist on disk: '{rel_clean}'")

    if not isinstance(alt_text, str) or not alt_text.strip():
        raise BuildValidationError(f"{context}: missing required WCAG descriptive alt text for '{rel_clean}'.")
    alt_clean = alt_text.strip()
    if len(alt_clean) < MIN_ALT_LENGTH:
        raise BuildValidationError(
            f"{context}: WCAG alt text is too short ({len(alt_clean)} chars; minimum {MIN_ALT_LENGTH}): '{alt_clean}'"
        )
    lowered = alt_clean.lower()
    if lowered in FORBIDDEN_ALT_VALUES or lowered.endswith(FORBIDDEN_ALT_EXTENSIONS):
        raise BuildValidationError(
            f"{context}: WCAG alt text must describe visual content, not use placeholder/filename '{alt_clean}'."
        )
    return rel_clean, alt_clean


def validate_video_poster_and_alt(video_rel, poster_rel, alt_text, context: str) -> tuple:
    if not isinstance(video_rel, str) or not video_rel.strip():
        raise BuildValidationError(f"{context}: 'video' path must be a non-empty string.")
    v_clean = video_rel.strip().replace("\\", "/")
    if v_clean.startswith("/") or ".." in v_clean.split("/"):
        raise BuildValidationError(f"{context}: video path '{v_clean}' must be a safe relative path.")
    if not v_clean.startswith("assets/video/") or not v_clean.lower().endswith(".mp4"):
        raise BuildValidationError(
            f"{context}: video path '{v_clean}' must be an .mp4 file under 'assets/video/' (never raw_input/)."
        )
    v_disk = ROOT / v_clean
    if not v_disk.is_file():
        raise BuildValidationError(f"{context}: referenced video does not exist on disk: '{v_clean}'")

    if not isinstance(poster_rel, str) or not poster_rel.strip():
        raise BuildValidationError(
            f"{context}: 'video_poster' is required whenever 'video' is populated ('{v_clean}')."
        )
    p_clean, alt_clean = validate_image_and_alt(poster_rel, alt_text, context)
    return v_clean, p_clean, alt_clean


def render_media_figure(
    entry: dict,
    figure_class: str,
    context: str,
    required: bool = False,
    lazy_img: bool = True,
    allow_link: bool = False,
) -> str:
    raw_caption = entry.get("caption")
    caption_html = ""
    if isinstance(raw_caption, str) and raw_caption.strip():
        caption_html = (
            f'<figcaption class="media-caption">'
            f'{esc_rich(raw_caption.strip(), f"{context}.caption")}</figcaption>'
        )

    video_val = entry.get("video")
    has_video = video_val is not None and (not isinstance(video_val, str) or video_val.strip() != "")
    if has_video:
        v_clean, p_clean, alt_clean = validate_video_poster_and_alt(
            video_val, entry.get("video_poster"), entry.get("image_alt"), context
        )
        if entry.get("image") is not None:
            validate_image_and_alt(entry["image"], entry.get("image_alt"), context)
        return (
            f'<figure class="{figure_class}">'
            '<div class="video-wrapper">'
            f'<video autoplay loop muted playsinline preload="metadata" '
            f'poster="{esc(p_clean)}" aria-label="{esc(alt_clean)}">'
            f'<source src="{esc(v_clean)}" type="video/mp4">'
            "</video>"
            '<button type="button" class="video-toggle" aria-label="Pause animation" data-paused="false">'
            '<span class="video-toggle-icon" aria-hidden="true"></span>'
            '<span class="video-toggle-label">Pause</span>'
            "</button>"
            "</div>"
            f"{caption_html}"
            "</figure>"
        )

    if entry.get("image") is not None:
        img_rel, img_alt = validate_image_and_alt(entry["image"], entry.get("image_alt"), context)
        lazy_attr = ' loading="lazy"' if lazy_img else ""
        img_tag = f'<img src="{esc(img_rel)}" alt="{esc(img_alt)}"{lazy_attr}>'
        raw_url = entry.get("url") if allow_link else None
        if raw_url is not None and str(raw_url).strip() != "":
            clean_url = validate_url(str(raw_url), f"{context}.url")
            inner = (
                f'<a class="hero-cover-link" href="{esc(clean_url)}" '
                f'target="_blank" rel="noopener noreferrer">{img_tag}</a>'
            )
        else:
            inner = img_tag
        if caption_html:
            return f'<figure class="{figure_class}"><div class="media-frame">{inner}</div>{caption_html}</figure>'
        return f'<figure class="{figure_class}">{inner}</figure>'

    if required:
        raise BuildValidationError(f"{context}: must provide either 'image' or 'video' (+ 'video_poster').")
    return ""


def compute_initials(full_name: str) -> str:
    tokens = [
        tok.strip()
        for tok in full_name.strip().split()
        if tok.strip() and tok.strip().lower() not in HONORIFIC_PREFIXES
    ]
    letters = []
    for tok in tokens:
        for ch in tok:
            if ch.isalpha():
                letters.append(ch.upper())
                break
    if not letters:
        return "?"
    if len(letters) == 1:
        return letters[0]
    return letters[0] + letters[-1]


def render_avatar(name: str, photo, photo_alt, size_class: str, context: str) -> str:
    if photo is None:
        initials = html.escape(compute_initials(name))
        return (
            f'<div class="avatar avatar-initials {size_class}" aria-hidden="true">'
            f"<span>{initials}</span></div>"
        )
    rel_path, clean_alt = validate_image_and_alt(photo, photo_alt, context)
    w_px, h_px = ("148", "197") if size_class == "avatar-lg" else ("108", "144")
    return (
        f'<img class="avatar avatar-photo {size_class}" '
        f'src="{html.escape(rel_path, quote=True)}" '
        f'alt="{html.escape(clean_alt, quote=True)}" '
        f'width="{w_px}" height="{h_px}" loading="lazy">'
    )


def esc(value: str) -> str:
    return html.escape(value, quote=True)


def esc_rich(value: str, context: str = "text") -> str:
    """HTML-escapes text while permitting balanced inline <sub> and <sup> tags."""
    if value.count("<sub>") != value.count("</sub>"):
        raise BuildValidationError(f"{context}: unbalanced <sub>...</sub> tags in '{value}'.")
    if value.count("<sup>") != value.count("</sup>"):
        raise BuildValidationError(f"{context}: unbalanced <sup>...</sup> tags in '{value}'.")
    escaped = html.escape(value, quote=True)
    return (
        escaped.replace("&lt;sub&gt;", "<sub>")
        .replace("&lt;/sub&gt;", "</sub>")
        .replace("&lt;sup&gt;", "<sup>")
        .replace("&lt;/sup&gt;", "</sup>")
    )


def render_site_meta(meta: dict) -> dict:
    if not isinstance(meta, dict):
        raise BuildValidationError("data/site_meta.json root must be a JSON object.")

    site_title = require_non_empty_str(meta, "site_title", "site_meta")
    site_url = validate_url(require_non_empty_str(meta, "site_url", "site_meta"), "site_meta.site_url")
    meta_desc = require_non_empty_str(meta, "meta_description", "site_meta")
    group_name = require_non_empty_str(meta, "group_name", "site_meta")

    if "affiliation_lines" in meta and meta["affiliation_lines"] is not None:
        raw_aff_lines = require_list(meta, "affiliation_lines", "site_meta")
        aff_lines = [str(item).strip() for item in raw_aff_lines if str(item).strip()]
        if not aff_lines:
            raise BuildValidationError("site_meta.affiliation_lines must contain at least one non-empty string.")
    else:
        affiliation_line = require_non_empty_str(meta, "affiliation_line", "site_meta")
        secondary_affs = meta.get("secondary_affiliations", [])
        if not isinstance(secondary_affs, list):
            raise BuildValidationError("site_meta.secondary_affiliations must be a list.")
        aff_lines = [affiliation_line] + [str(item).strip() for item in secondary_affs if str(item).strip()]

    header_affs_html = "\n          ".join(
        f'<span class="brand-affiliation">{esc(line)}</span>' for line in aff_lines
    )
    footer_affs_html = "\n        ".join(
        f'<p class="footer-affiliation">{esc(line)}</p>' for line in aff_lines
    )

    # Hero
    hero = meta.get("hero")
    if not isinstance(hero, dict):
        raise BuildValidationError("site_meta.hero must be an object.")
    raw_eyebrow = hero.get("eyebrow")
    hero_eyebrow_html = ""
    if raw_eyebrow is not None and str(raw_eyebrow).strip():
        hero_eyebrow_html = f'<p class="hero-eyebrow">{esc(str(raw_eyebrow).strip())}</p>'
    hero_title = require_non_empty_str(hero, "title", "site_meta.hero")
    raw_subtitle = hero.get("subtitle")
    hero_subtitle_html = ""
    if raw_subtitle is not None and str(raw_subtitle).strip():
        hero_subtitle_html = f'<p class="hero-subtitle">{esc(str(raw_subtitle).strip())}</p>'
    covers = require_list(hero, "covers", "site_meta.hero")
    covers_parts = []
    for idx, item in enumerate(covers):
        ctx = f"site_meta.hero.covers[{idx}]"
        if not isinstance(item, dict):
            raise BuildValidationError(f"{ctx} must be an object.")
        covers_parts.append(
            render_media_figure(item, "hero-cover-card", ctx, required=True, lazy_img=False, allow_link=True)
        )

    hero_featured_video_html = ""
    if hero.get("video") is not None and (not isinstance(hero.get("video"), str) or hero.get("video").strip() != ""):
        hero_featured_video_html = render_media_figure(
            hero, "hero-featured-video", "site_meta.hero", required=True, lazy_img=False
        )

    # Overview
    overview = meta.get("overview")
    if not isinstance(overview, dict):
        raise BuildValidationError("site_meta.overview must be an object.")
    overview_heading = require_non_empty_str(overview, "heading", "site_meta.overview")
    overview_media_html = render_media_figure(
        overview, "overview-figure", "site_meta.overview", required=False, lazy_img=False
    )
    overview_layout_class = (
        "overview-layout overview-layout-media" if overview_media_html else "overview-layout"
    )
    raw_lead = overview.get("lead")
    overview_lead_html = ""
    if raw_lead is not None and str(raw_lead).strip():
        overview_lead_html = f'<p class="overview-lead">{esc(str(raw_lead).strip())}</p>'
    overview_paras = require_list(
        overview, "paragraphs", "site_meta.overview", allow_empty=bool(overview_lead_html)
    )
    overview_paras_html = "\n          ".join(
        f"<p>{esc_rich(str(p).strip(), 'site_meta.overview')}</p>"
        for p in overview_paras
        if str(p).strip()
    )

    # External profile links
    links = meta.get("links", {})
    if not isinstance(links, dict):
        raise BuildValidationError("site_meta.links must be an object.")

    pub_header_btns = []
    footer_links = []

    scholar_url = links.get("google_scholar_url")
    if scholar_url is not None and str(scholar_url).strip() != "":
        scholar_clean = validate_url(str(scholar_url), "site_meta.links.google_scholar_url")
        pub_header_btns.append(
            f'<a class="btn btn-secondary" href="{esc(scholar_clean)}" '
            f'target="_blank" rel="noopener noreferrer">Google Scholar Profile</a>'
        )
        footer_links.append(
            f'<a href="{esc(scholar_clean)}" target="_blank" rel="noopener noreferrer">Google Scholar</a>'
        )

    orcid_url = links.get("orcid_url")
    if orcid_url is not None and str(orcid_url).strip() != "":
        orcid_clean = validate_url(str(orcid_url), "site_meta.links.orcid_url")
        pub_header_btns.append(
            f'<a class="btn btn-secondary" href="{esc(orcid_clean)}" '
            f'target="_blank" rel="noopener noreferrer">ORCID</a>'
        )
        footer_links.append(
            f'<a href="{esc(orcid_clean)}" target="_blank" rel="noopener noreferrer">ORCID</a>'
        )

    github_url = links.get("github_url")
    if github_url is not None and str(github_url).strip() != "":
        github_clean = validate_url(str(github_url), "site_meta.links.github_url")
        footer_links.append(
            f'<a href="{esc(github_clean)}" target="_blank" rel="noopener noreferrer">GitHub</a>'
        )

    # Contact
    contact = meta.get("contact")
    if not isinstance(contact, dict):
        raise BuildValidationError("site_meta.contact must be an object.")
    pi_contact_name = require_non_empty_str(contact, "pi_name", "site_meta.contact")
    dept_name = require_non_empty_str(contact, "department", "site_meta.contact")
    inst_name = require_non_empty_str(contact, "institution", "site_meta.contact")
    office_lines = require_list(contact, "office_lines", "site_meta.contact")
    email = require_non_empty_str(contact, "email", "site_meta.contact")
    if "@" not in email:
        raise BuildValidationError(f"site_meta.contact.email '{email}' is not a valid email address.")
    phone = contact.get("phone")
    phone_label = str(contact.get("phone_label", "Telephone")).strip() or "Telephone"

    footer_links.append(f'<a href="mailto:{esc(email)}">{esc(email)}</a>')

    office_html = "<br>".join(esc(str(line).strip()) for line in office_lines if str(line).strip())
    phone_block = ""
    if phone is not None and str(phone).strip():
        phone_clean = str(phone).strip()
        tel_digits = "".join(ch for ch in phone_clean if ch.isdigit() or ch == "+")
        phone_block = (
            f"<div><dt>{esc(phone_label)}</dt>"
            f'<dd><a href="tel:{esc(tel_digits)}">{esc(phone_clean)}</a></dd></div>'
        )

    contact_card_html = (
        '<h3 id="contact-heading">Contact &amp; Location</h3>'
        '<dl class="contact-dl">'
        f"<div><dt>Principal Investigator</dt><dd>{esc(pi_contact_name)}</dd></div>"
        f"<div><dt>Department &amp; Address</dt>"
        f"<dd>{esc(dept_name)}<br>{esc(inst_name)}<br>{office_html}</dd></div>"
        f'<div><dt>Email</dt><dd><a href="mailto:{esc(email)}">{esc(email)}</a></dd></div>'
        f"{phone_block}"
        "</dl>"
    )

    # Prospective Students (#join)
    prospective = meta.get("prospective_students")
    if not isinstance(prospective, dict):
        raise BuildValidationError("site_meta.prospective_students must be an object.")
    join_heading = require_non_empty_str(prospective, "heading", "site_meta.prospective_students")
    join_intro = require_non_empty_str(prospective, "intro", "site_meta.prospective_students")
    tracks = require_list(prospective, "tracks", "site_meta.prospective_students")
    tracks_parts = []
    for idx, tr in enumerate(tracks):
        if not isinstance(tr, dict):
            raise BuildValidationError(f"site_meta.prospective_students.tracks[{idx}] must be an object.")
        role = require_non_empty_str(tr, "role", f"prospective_students.tracks[{idx}]")
        instr = require_non_empty_str(tr, "instructions", f"prospective_students.tracks[{idx}]")
        tracks_parts.append(
            f'<article class="join-card">'
            f"<h3>{esc(role)}</h3>"
            f"<p>{esc(instr)}</p>"
            f"</article>"
        )

    # Footer
    footer = meta.get("footer")
    if not isinstance(footer, dict):
        raise BuildValidationError("site_meta.footer must be an object.")
    copyright_holder = require_non_empty_str(footer, "copyright_holder", "site_meta.footer")
    copyright_year = str(footer.get("copyright_year", "2026")).strip() or "2026"
    disclaimer = require_non_empty_str(footer, "disclaimer", "site_meta.footer")

    return {
        "SITE_TITLE": esc(site_title),
        "SITE_URL": esc(site_url),
        "META_DESCRIPTION": esc(meta_desc),
        "GROUP_NAME": esc(group_name),
        "HEADER_AFFILIATIONS_HTML": header_affs_html,
        "HERO_EYEBROW_HTML": hero_eyebrow_html,
        "HERO_TITLE": esc(hero_title),
        "HERO_SUBTITLE_HTML": hero_subtitle_html,
        "HERO_FEATURED_VIDEO_HTML": hero_featured_video_html,
        "HERO_COVERS_HTML": "\n          ".join(covers_parts),
        "OVERVIEW_HEADING": esc(overview_heading),
        "OVERVIEW_LAYOUT_CLASS": overview_layout_class,
        "OVERVIEW_MEDIA_HTML": overview_media_html,
        "OVERVIEW_LEAD_HTML": overview_lead_html,
        "OVERVIEW_PARAGRAPHS_HTML": overview_paras_html,
        "_PUB_HEADER_BTNS_HTML": "\n            ".join(pub_header_btns),
        "JOIN_HEADING": esc(join_heading),
        "JOIN_INTRO": esc(join_intro),
        "JOIN_TRACKS_HTML": "\n            ".join(tracks_parts),
        "CONTACT_CARD_HTML": contact_card_html,
        "FOOTER_GROUP_NAME": esc(group_name),
        "FOOTER_AFFILIATIONS_HTML": footer_affs_html,
        "FOOTER_LINKS_HTML": "\n        ".join(footer_links),
        "FOOTER_DISCLAIMER": esc(disclaimer),
        "COPYRIGHT_YEAR": esc(copyright_year),
        "COPYRIGHT_HOLDER": esc(copyright_holder),
    }


def render_research(research: dict) -> dict:
    if not isinstance(research, dict):
        raise BuildValidationError("data/research.json root must be a JSON object.")

    r_heading = require_non_empty_str(research, "heading", "research")
    r_intro = require_non_empty_str(research, "intro", "research")
    thrusts = require_list(research, "thrusts", "research")
    if not (3 <= len(thrusts) <= 6):
        raise BuildValidationError(f"research.thrusts should contain 3 to 6 core thrusts (found {len(thrusts)}).")

    thrust_cards = []
    for idx, th in enumerate(thrusts, start=1):
        ctx = f"research.thrusts[{idx - 1}]"
        if not isinstance(th, dict):
            raise BuildValidationError(f"{ctx} must be an object.")
        title = require_non_empty_str(th, "title", ctx)
        summary = require_non_empty_str(th, "summary", ctx)
        tags = th.get("keywords", [])
        if not isinstance(tags, list):
            raise BuildValidationError(f"{ctx}: 'keywords' must be a list.")

        fig_html = render_media_figure(th, "thrust-figure", ctx, required=False, lazy_img=True)

        tags_html = ""
        if tags:
            pills = "".join(
                f'<li class="tag-pill">{esc_rich(str(t).strip(), ctx)}</li>'
                for t in tags
                if str(t).strip()
            )
            tags_html = f'<ul class="tag-list" aria-label="Keywords">{pills}</ul>'

        thrust_cards.append(
            f'<article class="thrust-card">'
            f"{fig_html}"
            f'<div class="thrust-body">'
            f'<p class="thrust-number">Research Thrust 0{idx}</p>'
            f"<h3>{esc_rich(title, ctx)}</h3>"
            f"<p>{esc_rich(summary, ctx)}</p>"
            f"{tags_html}"
            f"</div>"
            f"</article>"
        )

    inst = research.get("instrumentation")
    if not isinstance(inst, dict):
        raise BuildValidationError("research.instrumentation must be an object.")
    i_heading = require_non_empty_str(inst, "heading", "research.instrumentation")
    i_intro = require_non_empty_str(inst, "intro", "research.instrumentation")
    capabilities = require_list(inst, "capabilities", "research.instrumentation")

    inst_cards = []
    for idx, cap in enumerate(capabilities):
        ctx = f"research.instrumentation.capabilities[{idx}]"
        if not isinstance(cap, dict):
            raise BuildValidationError(f"{ctx} must be an object.")
        cat = require_non_empty_str(cap, "category", ctx)
        title = require_non_empty_str(cap, "title", ctx)
        desc = require_non_empty_str(cap, "description", ctx)
        specs = cap.get("specs", [])
        if not isinstance(specs, list):
            raise BuildValidationError(f"{ctx}: 'specs' must be a list.")

        fig_html = render_media_figure(cap, "instrument-figure", ctx, required=False, lazy_img=True)

        specs_html = ""
        if specs:
            items = "".join(
                f"<li>{esc_rich(str(s).strip(), ctx)}</li>" for s in specs if str(s).strip()
            )
            specs_html = f'<ul class="spec-list">{items}</ul>'

        card_class = "instrument-card instrument-card-media" if fig_html else "instrument-card"
        inst_cards.append(
            f'<article class="{card_class}">'
            f"{fig_html}"
            f'<div class="instrument-body">'
            f'<p class="instrument-category">{esc(cat)}</p>'
            f"<h3>{esc_rich(title, ctx)}</h3>"
            f"<p>{esc_rich(desc, ctx)}</p>"
            f"{specs_html}"
            f"</div>"
            f"</article>"
        )

    return {
        "RESEARCH_HEADING": esc(r_heading),
        "RESEARCH_INTRO": esc(r_intro),
        "RESEARCH_THRUSTS_HTML": "\n          ".join(thrust_cards),
        "INSTRUMENTATION_HEADING": esc(i_heading),
        "INSTRUMENTATION_INTRO": esc(i_intro),
        "INSTRUMENTATION_ITEMS_HTML": "\n          ".join(inst_cards),
    }


def render_paper_card(paper: dict, ctx: str, seen_ids: set, require_featured_flag: bool) -> str:
    if not isinstance(paper, dict):
        raise BuildValidationError(f"{ctx} must be an object.")

    pid = require_non_empty_str(paper, "id", ctx)
    if pid in seen_ids:
        raise BuildValidationError(f"{ctx}: duplicate publication id '{pid}'.")
    seen_ids.add(pid)

    if require_featured_flag:
        if "featured" not in paper or not isinstance(paper["featured"], bool):
            raise BuildValidationError(f"{ctx}: 'featured' must be a boolean.")
        include_card = paper["featured"]
    else:
        featured_val = paper.get("featured", True)
        if not isinstance(featured_val, bool):
            raise BuildValidationError(f"{ctx}: optional 'featured' must be a boolean.")
        include_card = featured_val

    title = require_non_empty_str(paper, "title", ctx)
    authors = require_non_empty_str(paper, "authors", ctx)
    journal = require_non_empty_str(paper, "journal", ctx)
    year = paper.get("year")
    if not isinstance(year, int) or year < 1990 or year > 2100:
        raise BuildValidationError(f"{ctx}: 'year' must be a 4-digit integer.")
    citation_detail = require_non_empty_str(paper, "citation_detail", ctx)
    doi_url = validate_url(require_non_empty_str(paper, "doi_url", ctx), f"{ctx}.doi_url")
    takeaway = require_non_empty_str(paper, "takeaway", ctx)
    pub_figure_html = render_media_figure(paper, "pub-figure", ctx, required=True, lazy_img=True)

    badge_text = paper.get("highlight_badge")
    badge_html = ""
    if isinstance(badge_text, str) and badge_text.strip():
        badge_html = f'<span class="pub-badge">{esc(badge_text.strip())}</span>'

    raw_link_label = paper.get("link_label")
    if isinstance(raw_link_label, str) and raw_link_label.strip():
        link_label = raw_link_label.strip()
    elif "arxiv.org" in doi_url.lower():
        link_label = "Read Pre-Print (arXiv)"
    else:
        link_label = "Read Publication (DOI)"

    if not include_card:
        return ""

    return (
        f'<article class="pub-card" id="pub-{esc(pid)}">'
        f"{pub_figure_html}"
        f'<div class="pub-content">'
        f'<div class="pub-meta-top">'
        f'<span class="pub-journal">{esc(journal)}</span>'
        f'<span class="pub-year">{year}</span>'
        f"{badge_html}"
        f"</div>"
        f'<h3><a href="{esc(doi_url)}" target="_blank" rel="noopener noreferrer">{esc_rich(title, ctx)}</a></h3>'
        f'<p class="pub-authors">{esc(authors)}</p>'
        f'<p class="pub-citation">{esc(journal)} <strong>{year}</strong>, {esc_rich(citation_detail, ctx)}</p>'
        f'<p class="pub-takeaway">{esc_rich(takeaway, ctx)}</p>'
        f'<div class="pub-links">'
        f'<a class="pub-doi-link" href="{esc(doi_url)}" target="_blank" rel="noopener noreferrer">'
        f'{esc(link_label)}<span aria-hidden="true"> &rarr;</span></a>'
        f"</div>"
        f"</div>"
        f"</article>"
    )


def render_publications(pub_data: dict, pub_header_btns_html: str) -> dict:
    if not isinstance(pub_data, dict):
        raise BuildValidationError("data/publications.json root must be a JSON object.")

    seen_ids = set()
    header_links_block = (
        f'<div class="publications-header-links">\n            {pub_header_btns_html}\n          </div>'
        if pub_header_btns_html.strip()
        else ""
    )

    recent_cards = []
    if "recent_papers" in pub_data and pub_data["recent_papers"] is not None:
        recent_items = require_list(pub_data, "recent_papers", "publications", allow_empty=True)
        for idx, paper in enumerate(recent_items):
            card_html = render_paper_card(
                paper, f"publications.recent_papers[{idx}]", seen_ids, require_featured_flag=False
            )
            if card_html:
                recent_cards.append(card_html)

    kicker_text = str(pub_data.get("section_kicker") or "Select Publications").strip()
    if not kicker_text:
        kicker_text = "Select Publications"

    recent_section_html = ""
    if recent_cards:
        recent_heading = str(pub_data.get("recent_heading") or "Recent Papers and Pre-Prints").strip()
        if not recent_heading:
            recent_heading = "Recent Papers and Pre-Prints"
        raw_recent_intro = pub_data.get("recent_intro")
        recent_intro_html = ""
        if raw_recent_intro is not None and str(raw_recent_intro).strip():
            recent_intro_html = f'<p class="section-intro">{esc(str(raw_recent_intro).strip())}</p>'
        recent_grid_html = "\n          ".join(recent_cards)
        recent_section_html = (
            '<div class="pub-subsection">\n'
            '          <div class="section-header section-header-split">\n'
            "            <div>\n"
            f'              <p class="section-kicker">{esc(kicker_text)}</p>\n'
            f'              <h2 id="recent-publications-heading">{esc(recent_heading)}</h2>\n'
            f"              {recent_intro_html}\n"
            "            </div>\n"
            f"            {header_links_block}\n"
            "          </div>\n"
            '          <div class="publications-list">\n'
            f"          {recent_grid_html}\n"
            "          </div>\n"
            "        </div>"
        )
        featured_header_class = "section-header"
        featured_kicker_html = ""
        featured_header_links_html = ""
    else:
        featured_header_class = "section-header section-header-split"
        featured_kicker_html = f'<p class="section-kicker">{esc(kicker_text)}</p>'
        featured_header_links_html = header_links_block

    heading = require_non_empty_str(pub_data, "heading", "publications")
    raw_intro = pub_data.get("intro")
    intro_html = ""
    if raw_intro is not None and str(raw_intro).strip():
        intro_html = f'<p class="section-intro">{esc(str(raw_intro).strip())}</p>'
    items = require_list(pub_data, "papers", "publications")

    featured_cards = []
    for idx, paper in enumerate(items):
        card_html = render_paper_card(
            paper, f"publications.papers[{idx}]", seen_ids, require_featured_flag=True
        )
        if card_html:
            featured_cards.append(card_html)

    if len(featured_cards) == 0:
        raise BuildValidationError("publications.papers must include at least one featured=true paper.")

    foundational_cards = []
    if "foundational_papers" in pub_data and pub_data["foundational_papers"] is not None:
        foundational_items = require_list(pub_data, "foundational_papers", "publications", allow_empty=True)
        for idx, paper in enumerate(foundational_items):
            card_html = render_paper_card(
                paper, f"publications.foundational_papers[{idx}]", seen_ids, require_featured_flag=False
            )
            if card_html:
                foundational_cards.append(card_html)

    foundational_section_html = ""
    if foundational_cards:
        foundational_heading = str(
            pub_data.get("foundational_heading") or "Foundational & Pioneering Papers"
        ).strip()
        if not foundational_heading:
            foundational_heading = "Foundational & Pioneering Papers"
        raw_foundational_intro = pub_data.get("foundational_intro")
        foundational_intro_html = ""
        if raw_foundational_intro is not None and str(raw_foundational_intro).strip():
            foundational_intro_html = f'<p class="section-intro">{esc(str(raw_foundational_intro).strip())}</p>'
        foundational_grid_html = "\n          ".join(foundational_cards)
        foundational_section_html = (
            '<div class="pub-subsection">\n'
            '          <div class="section-header">\n'
            "            <div>\n"
            f'              <h2 id="foundational-publications-heading">{esc(foundational_heading)}</h2>\n'
            f"              {foundational_intro_html}\n"
            "            </div>\n"
            "          </div>\n"
            '          <div class="publications-list">\n'
            f"          {foundational_grid_html}\n"
            "          </div>\n"
            "        </div>"
        )

    return {
        "PUBLICATIONS_KICKER": esc(kicker_text),
        "RECENT_PUBLICATIONS_SECTION_HTML": recent_section_html,
        "FEATURED_HEADER_CLASS": featured_header_class,
        "FEATURED_KICKER_HTML": featured_kicker_html,
        "FEATURED_HEADER_LINKS_HTML": featured_header_links_html,
        "PUBLICATIONS_HEADING": esc(heading),
        "PUBLICATIONS_INTRO_HTML": intro_html,
        "PUBLICATIONS_GRID_HTML": "\n          ".join(featured_cards),
        "FOUNDATIONAL_PUBLICATIONS_SECTION_HTML": foundational_section_html,
    }


def render_team(team: dict, scholar_url) -> dict:
    if not isinstance(team, dict):
        raise BuildValidationError("data/team.json root must be a JSON object.")

    heading = require_non_empty_str(team, "heading", "team")

    # PI
    pi = team.get("pi")
    if not isinstance(pi, dict):
        raise BuildValidationError("team.pi must be an object.")
    pi_name = require_non_empty_str(pi, "name", "team.pi")
    pi_role = require_non_empty_str(pi, "role", "team.pi")
    pi_bio = require_non_empty_str(pi, "bio", "team.pi")
    pi_email = require_non_empty_str(pi, "email", "team.pi")
    pi_avatar = render_avatar(pi_name, pi.get("photo"), pi.get("photo_alt"), "avatar-lg", "team.pi")

    edu_list = require_list(pi, "education", "team.pi")
    honors_list = require_list(pi, "honors", "team.pi")

    edu_parts = []
    for idx, entry in enumerate(edu_list):
        ectx = f"team.pi.education[{idx}]"
        if isinstance(entry, str):
            if entry.strip():
                edu_parts.append(f"<li>{esc(entry.strip())}</li>")
        elif isinstance(entry, dict):
            line_text = require_non_empty_str(entry, "text", ectx)
            thesis_val = entry.get("thesis")
            thesis_url_val = entry.get("thesis_url")
            thesis_note_val = entry.get("thesis_note")
            pi_thesis_html = ""
            if isinstance(thesis_val, str) and thesis_val.strip():
                t_inner = f'<em>&ldquo;{esc_rich(thesis_val.strip(), ectx)}&rdquo;</em>'
                if thesis_url_val is not None and str(thesis_url_val).strip() != "":
                    clean_pi_turl = validate_url(str(thesis_url_val), f"{ectx}.thesis_url")
                    t_inner = (
                        f'<a href="{esc(clean_pi_turl)}" target="_blank" rel="noopener noreferrer">'
                        f"{t_inner}</a>"
                    )
                note_suffix = (
                    f" ({esc(thesis_note_val.strip())})"
                    if isinstance(thesis_note_val, str) and thesis_note_val.strip()
                    else ""
                )
                pi_thesis_html = f'<span class="pi-thesis">Thesis: {t_inner}{note_suffix}</span>'
            edu_parts.append(f"<li>{esc(line_text)}{pi_thesis_html}</li>")
        else:
            raise BuildValidationError(f"{ectx} must be a string or object.")
    edu_items = "".join(edu_parts)
    honors_items = "".join(f"<li>{esc(str(h).strip())}</li>" for h in honors_list if str(h).strip())

    pi_buttons = [f'<a class="btn btn-secondary" href="mailto:{esc(pi_email)}">Email {esc(pi_email)}</a>']
    if pi.get("orcid_url"):
        orcid_clean = validate_url(str(pi["orcid_url"]), "team.pi.orcid_url")
        pi_buttons.append(
            f'<a class="btn btn-secondary" href="{esc(orcid_clean)}" '
            f'target="_blank" rel="noopener noreferrer">ORCID</a>'
        )
    if scholar_url is not None and str(scholar_url).strip() != "":
        scholar_clean = validate_url(str(scholar_url), "site_meta.links.google_scholar_url")
        pi_buttons.append(
            f'<a class="btn btn-secondary" href="{esc(scholar_clean)}" '
            f'target="_blank" rel="noopener noreferrer">Google Scholar</a>'
        )

    pi_html = (
        '<article class="pi-card">'
        f"{pi_avatar}"
        '<div class="pi-body">'
        f'<h4 class="pi-name">{esc(pi_name)}</h4>'
        f'<p class="pi-role">{esc(pi_role)}</p>'
        f'<p class="pi-bio">{esc(pi_bio)}</p>'
        '<div class="pi-details-grid">'
        '<div><p class="pi-detail-label">Education &amp; Training</p>'
        f'<ul class="pi-detail-list">{edu_items}</ul></div>'
        '<div><p class="pi-detail-label">Selected Honors</p>'
        f'<ul class="pi-detail-list">{honors_items}</ul></div>'
        "</div>"
        f'<div class="pi-links">{"".join(pi_buttons)}</div>'
        "</div>"
        "</article>"
    )

    # Current Members
    current = require_list(team, "current", "team", allow_empty=True)
    current_cards = []
    for idx, mem in enumerate(current):
        ctx = f"team.current[{idx}]"
        if not isinstance(mem, dict):
            raise BuildValidationError(f"{ctx} must be an object.")
        m_name = require_non_empty_str(mem, "name", ctx)
        m_role = require_non_empty_str(mem, "role", ctx)
        m_photo = mem.get("photo", None)
        m_avatar = render_avatar(m_name, m_photo, mem.get("photo_alt"), "avatar-md", ctx)

        meta_lines = []
        if mem.get("years") and str(mem["years"]).strip():
            meta_lines.append(esc(str(mem["years"]).strip()))
        if mem.get("research_focus") and str(mem["research_focus"]).strip():
            meta_lines.append(esc(str(mem["research_focus"]).strip()))
        meta_html = f'<p class="member-meta">{" · ".join(meta_lines)}</p>' if meta_lines else ""

        current_cards.append(
            f'<article class="member-card">'
            f"{m_avatar}"
            f'<div class="member-info">'
            f'<h4 class="member-name">{esc(m_name)}</h4>'
            f'<p class="member-role">{esc(m_role)}</p>'
            f"{meta_html}"
            f"</div>"
            f"</article>"
        )

    # Alumni
    alumni = require_list(team, "alumni", "team", allow_empty=False)
    alumni_items = []
    for idx, alum in enumerate(alumni):
        ctx = f"team.alumni[{idx}]"
        if not isinstance(alum, dict):
            raise BuildValidationError(f"{ctx} must be an object.")
        a_name = require_non_empty_str(alum, "name", ctx)
        a_role = require_non_empty_str(alum, "role", ctx)
        a_year = str(alum.get("year", "")).strip()
        if not a_year:
            raise BuildValidationError(f"{ctx}: 'year' is required.")
        thesis = alum.get("thesis")
        thesis_url = alum.get("thesis_url")
        thesis_html = ""
        if isinstance(thesis, str) and thesis.strip():
            thesis_inner = f'<em>&ldquo;{esc_rich(thesis.strip(), ctx)}&rdquo;</em>'
            if thesis_url is not None and str(thesis_url).strip() != "":
                clean_turl = validate_url(str(thesis_url), f"{ctx}.thesis_url")
                thesis_inner = (
                    f'<a href="{esc(clean_turl)}" target="_blank" rel="noopener noreferrer">'
                    f"{thesis_inner}</a>"
                )
            thesis_html = f'<span class="alumni-thesis">Thesis: {thesis_inner}</span>'
        employer = alum.get("employer")
        employer_html = (
            f'<span class="alumni-employer">Current: {esc(str(employer).strip())}</span>'
            if isinstance(employer, str) and employer.strip()
            else ""
        )
        alumni_items.append(
            f'<li class="alumni-item">'
            f'<span class="alumni-name">{esc(a_name)}</span>'
            f'<span class="alumni-degree">{esc(a_role)} ({esc(a_year)})</span>'
            f"{thesis_html}"
            f"{employer_html}"
            f"</li>"
        )

    return {
        "TEAM_HEADING": esc(heading),
        "TEAM_PI_HTML": pi_html,
        "TEAM_CURRENT_HTML": "\n            ".join(current_cards),
        "TEAM_ALUMNI_HTML": "\n              ".join(alumni_items),
    }


def main() -> None:
    if not TEMPLATE_PATH.is_file():
        fail(f"Missing HTML template: {TEMPLATE_PATH}")
    for fav_rel in ("favicon.ico", "assets/img/favicon.svg", "assets/img/apple-touch-icon.png"):
        if not (ROOT / fav_rel).is_file():
            fail(f"Missing required favicon asset: {fav_rel}")

    try:
        site_meta = load_json("site_meta.json")
        research = load_json("research.json")
        publications = load_json("publications.json")
        team = load_json("team.json")

        tokens = {}
        meta_tokens = render_site_meta(site_meta)
        pub_header_btns_html = meta_tokens.pop("_PUB_HEADER_BTNS_HTML", "")
        tokens.update(meta_tokens)
        tokens.update(render_research(research))
        tokens.update(render_publications(publications, pub_header_btns_html))
        scholar_url = site_meta.get("links", {}).get("google_scholar_url")
        tokens.update(render_team(team, scholar_url))

        template_html = TEMPLATE_PATH.read_text(encoding="utf-8")
        compiled = template_html
        for key, value in tokens.items():
            placeholder = "{{" + key + "}}"
            if placeholder not in compiled:
                raise BuildValidationError(f"Template is missing expected placeholder {placeholder}.")
            compiled = compiled.replace(placeholder, value)

        if "{{" in compiled or "}}" in compiled:
            raise BuildValidationError("Unresolved {{PLACEHOLDER}} tokens remain in compiled HTML.")

        OUTPUT_PATH.write_text(compiled, encoding="utf-8")
    except BuildValidationError as exc:
        fail(str(exc))

    sys.stdout.write(
        f"[BUILD OK] Compiled {OUTPUT_PATH.name} ({OUTPUT_PATH.stat().st_size:,} bytes) "
        f"from data/*.json and templates/index.template.html.\n"
    )


if __name__ == "__main__":
    main()
