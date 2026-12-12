#!/usr/bin/env python3
"""Zero-dependency scientific video transcoding helper for the Flannigan Lab website.

Reads raw .avi, .mov, .gif, or .mp4 clips from raw_input/ (never modifying raw_input/)
and invokes ffmpeg to generate:
  1. Universal web H.264 MP4 in assets/video/<slug>.mp4
  2. Sharp first-frame poster image in assets/img/<section>/<slug>-poster.{webp,jpg,png}

Examples:
  python process_videos.py
  python process_videos.py raw_input/Video1_MoS2.avi --section publications --slug mos2-step-dynamics
"""

import argparse
import pathlib
import re
import shutil
import subprocess
import sys

ROOT = pathlib.Path(__file__).resolve().parent
RAW_INPUT_DIR = ROOT / "raw_input"
VIDEO_OUT_DIR = ROOT / "assets" / "video"
IMG_OUT_BASE = ROOT / "assets" / "img"
SUPPORTED_INPUT_EXTS = {".avi", ".mov", ".gif", ".mp4"}


def slugify(stem: str) -> str:
    cleaned = re.sub(r"[^a-zA-Z0-9]+", "-", stem.strip().lower()).strip("-")
    return cleaned or "video-clip"


def check_ffmpeg() -> str:
    ffmpeg_bin = shutil.which("ffmpeg")
    if not ffmpeg_bin:
        sys.stderr.write(
            "[ERROR] 'ffmpeg' was not found on your system PATH.\n"
            "Install it on Windows with:\n"
            "  winget install --id Gyan.FFmpeg -e\n"
        )
        sys.exit(1)
    return ffmpeg_bin


def supports_libwebp(ffmpeg_bin: str) -> bool:
    try:
        proc = subprocess.run(
            [ffmpeg_bin, "-hide_banner", "-encoders"],
            capture_output=True,
            text=True,
            check=False,
        )
        return "libwebp" in (proc.stdout or "")
    except OSError:
        return False


def discover_inputs(explicit_paths: list) -> list:
    if explicit_paths:
        resolved = []
        for raw_p in explicit_paths:
            p = pathlib.Path(raw_p)
            if not p.is_absolute():
                p = ROOT / p
            if not p.is_file():
                sys.stderr.write(f"[ERROR] Input video file not found: {raw_p}\n")
                sys.exit(1)
            if p.suffix.lower() not in SUPPORTED_INPUT_EXTS:
                sys.stderr.write(
                    f"[ERROR] Unsupported extension '{p.suffix}' for {p.name}. "
                    f"Expected one of: {', '.join(sorted(SUPPORTED_INPUT_EXTS))}\n"
                )
                sys.exit(1)
            resolved.append(p)
        return resolved

    if not RAW_INPUT_DIR.is_dir():
        sys.stdout.write("[INFO] raw_input/ directory does not exist yet. Nothing to transcode.\n")
        return []

    found = sorted(
        p for p in RAW_INPUT_DIR.rglob("*") if p.is_file() and p.suffix.lower() in SUPPORTED_INPUT_EXTS
    )
    if not found:
        sys.stdout.write(
            "[INFO] No .avi, .mov, .gif, or .mp4 files currently in raw_input/. Pipeline is ready.\n"
        )
    return found


def transcode_clip(
    ffmpeg_bin: str,
    src_path: pathlib.Path,
    slug: str,
    poster_subdir: str,
    poster_ext: str,
) -> tuple:
    VIDEO_OUT_DIR.mkdir(parents=True, exist_ok=True)
    poster_dir = IMG_OUT_BASE / poster_subdir
    poster_dir.mkdir(parents=True, exist_ok=True)

    mp4_dest = VIDEO_OUT_DIR / f"{slug}.mp4"
    poster_dest = poster_dir / f"{slug}-poster.{poster_ext}"

    # 1. Universal web H.264 MP4 (even dimensions, yuv420p, muted, faststart, CRF 20)
    mp4_cmd = [
        ffmpeg_bin,
        "-nostdin",
        "-hide_banner",
        "-loglevel",
        "error",
        "-y",
        "-i",
        str(src_path),
        "-c:v",
        "libx264",
        "-pix_fmt",
        "yuv420p",
        "-vf",
        "scale=trunc(iw/2)*2:trunc(ih/2)*2",
        "-an",
        "-movflags",
        "+faststart",
        "-crf",
        "20",
        str(mp4_dest),
    ]
    res_mp4 = subprocess.run(mp4_cmd, capture_output=True, text=True, check=False)
    if res_mp4.returncode != 0:
        sys.stderr.write(f"[ERROR] ffmpeg MP4 transcode failed for {src_path.name}:\n{res_mp4.stderr}\n")
        sys.exit(1)

    # 2. Sharp first-frame poster image
    poster_cmd = [
        ffmpeg_bin,
        "-nostdin",
        "-hide_banner",
        "-loglevel",
        "error",
        "-y",
        "-i",
        str(src_path),
        "-vf",
        "scale=trunc(iw/2)*2:trunc(ih/2)*2",
        "-frames:v",
        "1",
    ]
    if poster_ext == "webp":
        poster_cmd.extend(["-c:v", "libwebp", "-lossless", "0", "-compression_level", "6", "-q:v", "88"])
    elif poster_ext == "jpg":
        poster_cmd.extend(["-q:v", "2"])
    poster_cmd.append(str(poster_dest))

    res_poster = subprocess.run(poster_cmd, capture_output=True, text=True, check=False)
    if res_poster.returncode != 0:
        sys.stderr.write(
            f"[ERROR] ffmpeg poster extraction failed for {src_path.name}:\n{res_poster.stderr}\n"
        )
        sys.exit(1)

    return mp4_dest, poster_dest


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Transcode raw scientific video clips from raw_input/ to web MP4 + poster image."
    )
    parser.add_argument(
        "inputs",
        nargs="*",
        help="Optional path(s) to raw .avi/.mov/.gif/.mp4 files. Defaults to scanning raw_input/.",
    )
    parser.add_argument(
        "--section",
        choices=("research", "publications"),
        default="research",
        help="Target assets/img/<section>/ subdirectory for the first-frame poster (default: research).",
    )
    parser.add_argument(
        "--slug",
        default=None,
        help="Optional custom output filename slug (valid when processing a single input file).",
    )
    parser.add_argument(
        "--poster-format",
        choices=("auto", "webp", "jpg", "png"),
        default="auto",
        help="Poster image format; 'auto' uses .webp when libwebp is available, else .jpg.",
    )
    args = parser.parse_args()

    if args.slug and len(args.inputs) > 1:
        sys.stderr.write("[ERROR] --slug can only be specified when transcoding a single input file.\n")
        sys.exit(1)

    ffmpeg_bin = check_ffmpeg()
    inputs = discover_inputs(args.inputs)
    if not inputs:
        return

    if args.poster_format == "auto":
        poster_ext = "webp" if supports_libwebp(ffmpeg_bin) else "jpg"
    else:
        poster_ext = args.poster_format

    for src in inputs:
        clip_slug = slugify(args.slug) if (args.slug and len(inputs) == 1) else slugify(src.stem)
        mp4_out, poster_out = transcode_clip(ffmpeg_bin, src, clip_slug, args.section, poster_ext)
        mp4_rel = mp4_out.relative_to(ROOT).as_posix()
        poster_rel = poster_out.relative_to(ROOT).as_posix()
        sys.stdout.write(
            f"[VIDEO OK] {src.name}\n"
            f"  -> MP4:    {mp4_rel} ({mp4_out.stat().st_size:,} bytes)\n"
            f"  -> Poster: {poster_rel} ({poster_out.stat().st_size:,} bytes)\n"
            f'  JSON fields:\n'
            f'    "video": "{mp4_rel}",\n'
            f'    "video_poster": "{poster_rel}",\n'
            f'    "image_alt": "<Descriptive WCAG 2.1 AA summary of the scientific animation>"\n'
        )


if __name__ == "__main__":
    main()
