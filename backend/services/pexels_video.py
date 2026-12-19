"""
EduGenAI - Pexels Video Engine
Fetches, processes, and formats real HD motion video clips for educational scenes.
Provides authentic documentary and scientific motion instead of static slideshows.
"""

import os
import re
import logging
import asyncio
import requests
import subprocess
import tempfile
import shutil
from pathlib import Path
from typing import Optional, List
from PIL import Image, ImageDraw

from config import BASE_DIR
from services.text_renderer import draw_text_pil, get_text_size

logger = logging.getLogger(__name__)

PEXELS_API_KEY = os.getenv("PEXELS_API_KEY", "").strip()
PEXELS_VIDEO_SEARCH_URL = "https://api.pexels.com/videos/search"
WIDTH = 854
HEIGHT = 480


def _clean_ascii(text: str) -> str:
    """Extract English keywords from any text, ignoring non-ASCII characters."""
    cleaned = re.sub(r"[^\x00-\x7F]+", " ", str(text or ""))
    cleaned = re.sub(r"[\.,;:!?()\[\]{}_\"'\\/|<>@#$%^&*~`+=]+", " ", cleaned)
    cleaned = re.sub(r"\s+", " ", cleaned).strip()
    return cleaned


def _extract_search_candidates(scene: dict, topic: str) -> List[str]:
    """Build prioritize list of concise, high-yield English video search terms."""
    candidates = []

    # 1. scene image_keywords (LLM generates these in English)
    kws = scene.get("image_keywords", [])
    if isinstance(kws, list) and kws:
        clean_kws = [_clean_ascii(k) for k in kws if _clean_ascii(k)]
        if clean_kws:
            candidates.append(" ".join(clean_kws[:3]))
            if len(clean_kws) >= 2:
                candidates.append(" ".join(clean_kws[:2]))

    # 2. visual_prompt / visual_description (clean English words)
    v_desc = _clean_ascii(scene.get("visual_prompt") or scene.get("visual_description", ""))
    words = [w for w in v_desc.split() if len(w) > 3 and w.lower() not in (
        "scene", "image", "shows", "showing", "detailed", "illustration", "camera", "concept"
    )]
    if words:
        candidates.append(" ".join(words[:4]))
        candidates.append(" ".join(words[:2]))

    # 3. Clean topic + scene title keywords
    clean_topic = _clean_ascii(topic)
    clean_title = _clean_ascii(scene.get("title", ""))
    title_words = [w for w in clean_title.split() if len(w) > 3 and w.lower() not in ("scene", "step", "part")]
    if title_words and clean_topic:
        candidates.append(f"{' '.join(title_words[:2])} {clean_topic}".strip())
    elif clean_topic:
        candidates.append(clean_topic)

    # 4. Fallback broad topic
    if clean_topic:
        candidates.append(clean_topic)

    # Deduplicate while preserving order
    seen = set()
    result = []
    for c in candidates:
        norm = c.lower().strip()
        if norm and len(norm) >= 3 and norm not in seen:
            seen.add(norm)
            result.append(norm)

    return result


def _search_and_download_pexels_multi_sync(
    candidates: List[str],
    temp_dir: str,
    max_clips: int = 2,
) -> List[str]:
    """Search Pexels Video API and download up to max_clips distinct MP4 clips with user-agent protection."""
    if not PEXELS_API_KEY:
        logger.warning("Pexels API key not configured.")
        return []

    headers = {
        "Authorization": PEXELS_API_KEY,
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
    }

    collected_urls = []
    for cand in candidates[:3]:
        try:
            params = {
                "query": cand,
                "per_page": 5,
                "orientation": "landscape",
            }
            logger.info("🔍 Pexels Video Search: '%s'...", cand)
            resp = requests.get(PEXELS_VIDEO_SEARCH_URL, headers=headers, params=params, timeout=10)
            if resp.status_code == 200:
                videos = resp.json().get("videos", [])
                for v in videos:
                    files = v.get("video_files", [])
                    mp4s = [
                        (f.get("width") or 0, f.get("link"))
                        for f in files
                        if f.get("link") and (f.get("file_type") == "video/mp4" or ".mp4" in f.get("link"))
                    ]
                    if mp4s:
                        mp4s.sort(key=lambda x: abs(x[0] - 960))
                        best_link = mp4s[0][1]
                        if best_link not in collected_urls:
                            collected_urls.append(best_link)
                            if len(collected_urls) >= max_clips:
                                break
            if len(collected_urls) >= max_clips:
                break
        except Exception as e:
            logger.warning("Pexels search candidate '%s' error: %s", cand, e)

    downloaded_paths = []
    for idx, url in enumerate(collected_urls):
        clip_path = os.path.join(temp_dir, f"clip_{idx}.mp4")
        try:
            logger.info("📥 Downloading Pexels video clip %d from: %s", idx + 1, url[:70])
            with requests.get(url, headers={"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64)"}, stream=True, timeout=20) as r:
                if r.status_code == 200:
                    with open(clip_path, "wb") as f:
                        for chunk in r.iter_content(chunk_size=1024 * 256):
                            f.write(chunk)
                    if os.path.exists(clip_path) and os.path.getsize(clip_path) > 30000:
                        downloaded_paths.append(clip_path)
        except Exception as err:
            logger.warning("Error downloading clip %d: %s", idx, err)

    return downloaded_paths


def _create_title_overlay_png(title: str, lang_code: str = "en", output_png: str = None) -> str:
    """Generate a 854x480 RGBA transparent overlay with gradient bars and top-left scene badge."""
    overlay = Image.new("RGBA", (WIDTH, HEIGHT), (0, 0, 0, 0))
    draw = ImageDraw.Draw(overlay)

    # Top subtle gradient for title legibility
    for y in range(85):
        alpha = int(140 * (1.0 - y / 85.0))
        draw.line([(0, y), (WIDTH, y)], fill=(0, 0, 0, alpha))

    # Bottom subtle gradient for subtitle legibility
    for y in range(HEIGHT - 90, HEIGHT):
        alpha = int(150 * ((y - (HEIGHT - 90)) / 90.0))
        draw.line([(0, y), (WIDTH, y)], fill=(0, 0, 0, alpha))

    # Title badge in top-left
    title_text = str(title or "").strip()
    if title_text:
        # Measure text width
        try:
            tw, th = get_text_size(title_text, font_size=18, lang_code=lang_code)
        except Exception:
            tw, th = len(title_text) * 11, 22

        pill_w = max(160, min(WIDTH - 60, tw + 36))
        pill_h = 38
        x0, y0 = 24, 20
        x1, y1 = x0 + pill_w, y0 + pill_h

        # Rounded pill badge
        draw.rounded_rectangle(
            [(x0, y0), (x1, y1)],
            radius=10,
            fill=(15, 23, 42, 225),
            outline=(56, 189, 248, 255),
            width=2,
        )

        # Draw title text inside pill
        try:
            draw_text_pil(
                overlay,
                (x0 + 16, y0 + 8),
                title_text,
                font_size=18,
                fill=(255, 255, 255, 255),
                bold=True,
                lang_code=lang_code,
            )
        except Exception:
            draw.text((x0 + 16, y0 + 8), title_text, fill=(255, 255, 255, 255))

    out = output_png or tempfile.mktemp(suffix=".png")
    overlay.save(out, "PNG")
    return out


def _format_video_with_ffmpeg_sync(
    input_videos: List[str],
    overlay_png: str,
    target_duration: float,
    output_video: str,
) -> bool:
    """
    Format up to 2 distinct video clips into a single documentary-grade scene.
    If 2 clips are present, cuts between them halfway (dur/2 each) for cinematic B-roll pacing.
    Composites the transparent title pill badge & subtle gradients.
    """
    if not input_videos:
        return False

    try:
        if len(input_videos) >= 2:
            dur1 = target_duration * 0.5
            dur2 = target_duration - dur1
            filter_str = (
                f"[0:v]scale=854:480:force_original_aspect_ratio=increase,crop=854:480,fps=25,setsar=1,trim=0:{dur1:.2f},setpts=PTS-STARTPTS[v0]; "
                f"[1:v]scale=854:480:force_original_aspect_ratio=increase,crop=854:480,fps=25,setsar=1,trim=0:{dur2:.2f},setpts=PTS-STARTPTS[v1]; "
                f"[v0][v1]concat=n=2:v=1:a=0[vcat]; "
                f"[vcat][2:v]overlay=0:0[vout]"
            )
            cmd = [
                "ffmpeg",
                "-y",
                "-loglevel", "error",
                "-stream_loop", "-1", "-i", str(input_videos[0]),
                "-stream_loop", "-1", "-i", str(input_videos[1]),
                "-i", str(overlay_png),
                "-filter_complex", filter_str,
                "-map", "[vout]",
                "-t", f"{target_duration:.2f}",
                "-c:v", "libx264",
                "-preset", "ultrafast",
                "-crf", "22",
                "-pix_fmt", "yuv420p",
                "-an",
                str(output_video),
            ]
        else:
            filter_str = (
                "[0:v]scale=854:480:force_original_aspect_ratio=increase,crop=854:480,fps=25,setsar=1[vbase]; "
                "[vbase][1:v]overlay=0:0[vout]"
            )
            cmd = [
                "ffmpeg",
                "-y",
                "-loglevel", "error",
                "-stream_loop", "-1", "-i", str(input_videos[0]),
                "-i", str(overlay_png),
                "-filter_complex", filter_str,
                "-map", "[vout]",
                "-t", f"{target_duration:.2f}",
                "-c:v", "libx264",
                "-preset", "ultrafast",
                "-crf", "22",
                "-pix_fmt", "yuv420p",
                "-an",
                str(output_video),
            ]

        logger.info("🎬 Encoding scene motion video with %d clip(s) (duration: %.1fs)...", len(input_videos), target_duration)
        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=120)
        if proc.returncode == 0 and os.path.exists(output_video) and os.path.getsize(output_video) > 50000:
            logger.info("✅ Scene video successfully generated: %s (%.1f MB, %d clips)", output_video, os.path.getsize(output_video) / (1024 * 1024), len(input_videos))
            return True
        else:
            logger.warning("FFmpeg video processing failed: %s", proc.stderr[:200])
    except Exception as exc:
        logger.warning("Error running FFmpeg on video clip: %s", exc)

    return False


async def fetch_scene_real_video(
    scene: dict,
    topic: str,
    duration: float,
    output_path: str,
    lang_code: str = "en",
) -> Optional[str]:
    """
    Search Pexels Video, download real HD motion clips (up to 2 per scene for B-roll cutaways),
    format with high-end badges, and save to output_path.
    Returns output_path on success, or None on failure.
    """
    candidates = _extract_search_candidates(scene, topic)
    if not candidates:
        logger.info("No viable video search terms extracted for scene '%s'", scene.get("title", ""))
        return None

    temp_dir = tempfile.mkdtemp(prefix="pexels_vid_")
    overlay_path = os.path.join(temp_dir, "overlay.png")

    try:
        downloaded_clips = await asyncio.to_thread(_search_and_download_pexels_multi_sync, candidates, temp_dir, 2)
        if not downloaded_clips:
            return None

        # Create title & gradient overlay
        title = scene.get("title", "")
        await asyncio.to_thread(_create_title_overlay_png, title, lang_code, overlay_path)

        # Composite video using FFmpeg
        success = await asyncio.to_thread(
            _format_video_with_ffmpeg_sync,
            downloaded_clips,
            overlay_path,
            duration,
            output_path,
        )

        if success:
            return output_path

    except Exception as exc:
        logger.warning("fetch_scene_real_video failed: %s", exc)
    finally:
        # Cleanup temporary downloaded files
        if os.path.exists(temp_dir):
            try:
                shutil.rmtree(temp_dir, ignore_errors=True)
            except OSError:
                pass

    return None

