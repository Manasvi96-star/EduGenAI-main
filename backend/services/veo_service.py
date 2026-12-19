"""
EduGenAI - Google Gemini Veo Video Generation Service

Uses Google GenAI SDK (google-genai) to generate cinematic, educational
AI video clips using Google's Veo 2 / Veo 3 models.
Falls back seamlessly to local animation/manim if API balance or quotas fail.
"""

import logging
import os
import time
import tempfile
import asyncio
from typing import Optional
from google import genai
from google.genai import types

from config import GEMINI_API_KEY

logger = logging.getLogger(__name__)

# Default Veo model identifier on Google GenAI API
DEFAULT_VEO_MODEL = "veo-2.0-generate-001"


def _generate_veo_sync(prompt: str, model_name: str, output_path: str) -> Optional[str]:
    """
    Synchronous worker executed in a background thread to handle
    the long-polling operation required by the Veo video model.
    """
    api_key = (GEMINI_API_KEY or os.getenv("GEMINI_API_KEY", "")).strip()
    if not api_key:
        logger.warning("GEMINI_API_KEY not configured for Veo video generation.")
        return None

    client = genai.Client(api_key=api_key)

    enhanced_prompt = (
        f"{prompt.strip()}. "
        "Educational scientific visualization, 3D animated lesson, clear smooth camera movement, "
        "photorealistic details, cinematic lighting, 4k resolution, no watermark, no text distortion."
    )

    logger.info("🎨 Requesting Gemini Veo video with prompt: '%s'...", prompt[:70])

    try:
        operation = client.models.generate_videos(
            model=model_name,
            prompt=enhanced_prompt,
            config=types.GenerateVideosConfig(
                aspect_ratio="16:9",
                person_generation="allow_adult",
            ),
        )

        logger.info("⏳ Veo video generation in progress... Polling for completion.")
        poll_count = 0
        max_polls = 40  # 40 * 10s = ~6.5 minutes max timeout

        while not operation.done and poll_count < max_polls:
            time.sleep(10)
            poll_count += 1
            if poll_count % 3 == 0:
                logger.info("⏳ Still waiting for Veo video generation... (%ds elapsed)", poll_count * 10)

        if not operation.done:
            logger.warning("⚠️ Veo video generation timed out after %ds.", poll_count * 10)
            return None

        # Check response
        if operation.response and operation.response.generated_videos:
            for generated_video in operation.response.generated_videos:
                video_file = generated_video.video
                downloaded_bytes = client.files.download(file=video_file)

                with open(output_path, "wb") as f:
                    f.write(downloaded_bytes)

                logger.info("✅ Gemini Veo video saved successfully: %s", output_path)
                return output_path

        logger.warning("⚠️ Veo generation finished but no generated videos returned: %s", operation)
        return None

    except Exception as e:
        logger.warning("⚠️ Gemini Veo video generation failed: %s. Using local fallback.", e)
        return None


async def generate_veo_scene_video(
    prompt: str,
    output_path: Optional[str] = None,
    model_name: Optional[str] = None,
) -> Optional[str]:
    """
    Asynchronously generate an educational video clip using Google Veo.
    Returns path to downloaded MP4 file, or None if failed.
    """
    model = model_name or os.getenv("VEO_MODEL", DEFAULT_VEO_MODEL)
    out_file = output_path or tempfile.mktemp(suffix=".mp4")

    # Run in asyncio threadpool to avoid blocking the event loop
    return await asyncio.to_thread(_generate_veo_sync, prompt, model, out_file)

