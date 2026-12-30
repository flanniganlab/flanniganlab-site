# AGENTS.md — Flannigan Lab Website Architecture & Maintenance Rules

This repository powers the official external website for **The Flannigan Lab** (Department of Chemical Engineering and Materials Science, University of Minnesota), hosted on GitHub Pages at `https://www.flanniganlab.org`.

All AI agents and human maintainers working in this repository must follow these permanent architectural, accessibility, compliance, and Git-safety rules.

---

## 1. Strict Separation of Data, Layout, and Compiled Output

### Content Layer (Source of Truth for Copy & Records)
All website text, metadata, publications, and roster entries live **strictly** in JSON data files under `data/`:
- `data/site_meta.json` — Hero title/subtitle, lab overview, contact/office details, Google Scholar URL, prospective student instructions, and footer disclaimer.
- `data/research.json` — Core research thrusts and experimental instrumentation/capabilities.
- `data/publications.json` — Recent publications and pre-prints (`recent_papers`), featured publications (`papers`), and foundational & pioneering publications (`foundational_papers`) (`id`, `featured`, `title`, `authors`, `journal`, `year`, `citation_detail`, `doi_url`, optional `link_label`, `takeaway`, `image`, and required WCAG `image_alt`).
- `data/team.json` — Principal Investigator (`pi`), current group members (`current`, where `photo` is optional and defaults to `null` for clean auto-generated initials avatars), and group alumni (`alumni`).

### Presentation Layer (Layout, Styling & Progressive Enhancement)
All structural markup, styling, and client-side behavior live **strictly** in:
- `templates/index.template.html` — Semantic HTML5 single-page layout using `{{PLACEHOLDER}}` tokens.
- `assets/css/styles.css` — Responsive stylesheet (desktop/tablet/mobile, sticky smooth-scroll navigation, `prefers-reduced-motion` support, WCAG 2.1 AA contrast and focus states).
- `assets/js/main.js` — Minimal progressive JavaScript (mobile navigation toggle and collapsible alumni accordion).

### Web-Optimized Media Layer
- `assets/img/research/` — Web-optimized figures and video poster frames for research thrusts and instrumentation.
- `assets/img/publications/` — Web-optimized figures, cover art, and video poster frames for featured publications.
- `assets/img/team/` — Web-optimized portraits for team members (optional; `null` renders accessible initials avatars).
- `assets/video/` — Web-optimized H.264 `.mp4` looping scientific video clips transcoded via `process_videos.py`.

### Compiler & Generated Output
- `build.py` — Zero-dependency Python 3 standard-library compiler (`pathlib`, `json`, `html`, `sys` only). Validates JSON schemas, verifies that every referenced image file exists on disk, enforces non-empty descriptive WCAG `alt` text on all images, generates initials avatars when `photo` is `null`, and compiles `index.html`.
- `index.html` — **Compiled build artifact** served by GitHub Pages.

---

## 2. Routine Content Maintenance Workflow

1. **Routine content updates** (adding or archiving publications, adding or graduating team members, updating announcements, contact info, or research descriptions) must **ONLY** modify:
   - `data/*.json`
   - `assets/img/*`
2. After updating `data/*.json` or `assets/img/*`, always compile by running:
   ```powershell
   python build.py
   ```
3. **NEVER hand-edit `index.html`**. Any manual edits to `index.html` will be overwritten on the next run of `python build.py`.
4. **NEVER modify `templates/index.template.html`, `assets/css/styles.css`, `assets/js/main.js`, or `build.py` during routine content updates** unless a layout, design, or compiler feature change is explicitly requested.

---

## 3. Raw Input & Git Safety

- `raw_input/` holds unedited source documents (CVs, full-text PDFs, high-resolution cover art, notes).
- **Never commit `raw_input/` to Git** (enforced via `.gitignore`).
- **Never modify, rename, or delete files inside `raw_input/`** unless explicitly instructed; always read from `raw_input/` and write optimized copies into `assets/img/`.

---

## 4. WCAG 2.1 AA Accessibility & University of Minnesota Compliance

- **WCAG 2.1 AA Accessibility**:
  - Maintain at least **4.5:1** contrast ratio for normal text and **3:1** for large text/UI components.
  - Preserve logical `h1` -> `h2` -> `h3` heading hierarchy, semantic ARIA landmarks (`header`, `nav`, `main`, `section`, `footer`), a working skip-to-content link, and visible `:focus-visible` keyboard indicators.
  - Every figure in `data/*.json` must include non-empty, descriptive `image_alt` text (`build.py` fails the build if missing or empty).
  - Respect `prefers-reduced-motion: reduce` in CSS and JS.
- **UMN Brand & Policy Compliance**:
  - **Do NOT** use official UMN/CSE header/footer templates or restricted University of Minnesota logos, marks, or wordmarks.
  - Display plain-text academic affiliation: *"Department of Chemical Engineering and Materials Science | University of Minnesota"*.
  - Keep the independent-hosting disclaimer in the site footer confirming this is an independently hosted faculty research group website and its contents do not constitute official University of Minnesota statements.

---

## 5. Video Ingestion Workflow

Whenever raw scientific video clips (`.avi`, `.mov`, `.gif`, or `.mp4`) are placed into `raw_input/` and requested for the hero section, a research thrust, instrumentation card, or featured publication:

1. **Transcode without touching `raw_input/`**:
   Run `process_videos.py` to generate a universally compatible muted H.264 `.mp4` (`yuv420p`, even pixel dimensions, `+faststart`, CRF 20) in `assets/video/<slug>.mp4` and a sharp first-frame poster image in `assets/img/<section>/<slug>-poster.webp` (or `.jpg`/`.png` fallback):
   ```powershell
   python process_videos.py raw_input/<clip_filename> --section research --slug <descriptive-slug>
   ```
   *(Running `python process_videos.py` with no file arguments scans and transcodes all `.avi`, `.mov`, `.gif`, and `.mp4` files in `raw_input/`.)*
2. **Update only `data/*.json`**:
   Add `"video"`, `"video_poster"`, and a descriptive `"image_alt"` (`>= 10` characters, used as the `<video>` `aria-label`) to the target entry in `data/site_meta.json` (`hero` or `hero.covers`), `data/research.json` (`thrusts` or `instrumentation.capabilities`), or `data/publications.json` (`papers`):
   ```json
   "video": "assets/video/<descriptive-slug>.mp4",
   "video_poster": "assets/img/research/<descriptive-slug>-poster.webp",
   "image_alt": "4D UEM movie of coherent acoustic-phonon wavefronts propagating from a crystal step edge in 2H-MoS2."
   ```
   *(When `"video"` is omitted or `null`, `build.py` renders the static `"image"` as usual.)*
3. **Compile without touching templates/CSS/JS**:
   Run `python build.py` to validate that both the `.mp4` and poster image exist on disk, enforce descriptive WCAG `alt` text, render the accessible `<video>` container with its WCAG 2.2.2 bottom-right Pause/Play button and `prefers-reduced-motion` auto-pause support, and compile `index.html`.

---

## 6. Deployment Workflow

Whenever asked to push or publish website changes to GitHub Pages (`flanniganlab/flanniganlab-site` -> `https://www.flanniganlab.org`):

1. **Compile first**: Always run `python build.py` and verify it exits with `[BUILD OK]` and zero validation errors.
2. **Verify Git safety**: Run `git status` and confirm that `raw_input/` (and `Old Website Files/`) remain strictly ignored/untracked and that the root `CNAME` file contains `www.flanniganlab.org`.
3. **Stage, commit, and push**:
   ```powershell
   git add -A
   git commit -m "<Clear summary of content or architecture update>"
   git push origin main
   ```
