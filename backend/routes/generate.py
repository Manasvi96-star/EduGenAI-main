"""
EduGenAI - Generate Route
Main API endpoint for the complete content → video pipeline.
Handles file uploads (text, image, PDF) and orchestrates all AI modules.
"""
import logging
import sys
import uuid
from pathlib import Path
from fastapi import APIRouter, UploadFile, File, Form, HTTPException
from typing import Optional

from services.ocr import extract_text_from_image, extract_text_from_pdf
from services.document_reader import extract_text_from_docx, extract_text_from_pptx
from services.audio_input import extract_text_from_audio
from services.knowledge_base import enrich_with_knowledge_base
from services.filter_model import filter_content
from services.summarizer_model import summarize_text
from services.llm import generate_scenes
from services.translation import translate_scenes
from services.emotion import detect_scene_emotions
from services.tts import generate_scene_audio
from services.video import generate_video
from services.subtitle import generate_subtitles
from services.quiz_model import generate_quiz_from_model
from services.sharing import save_video_record
from config import SUPPORTED_LANGUAGES

from utils.file_handler import handle_uploaded_file
from utils.helpers import generate_job_id
from models.response_models import GenerateResponse, OCRResponse

from fastapi import APIRouter, UploadFile, File, Form, HTTPException, Request

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/generate", tags=["Generate"])


def _safe_print(*args, **kwargs):
    """Safe print that won't crash on Windows when non-ASCII (Kannada, Hindi, etc.) text is output."""
    try:
        msg = " ".join(str(a) for a in args)
        sys.stdout.write(msg + "\n")
        sys.stdout.flush()
    except (UnicodeEncodeError, UnicodeDecodeError):
        try:
            msg = " ".join(str(a) for a in args)
            safe_msg = msg.encode("ascii", errors="replace").decode("ascii")
            sys.stdout.write(safe_msg + "\n")
            sys.stdout.flush()
        except Exception:
            pass


@router.post("/full-pipeline", response_model=GenerateResponse)
async def full_pipeline(
    request: Request,
    file: Optional[UploadFile] = File(None),
    text: Optional[str] = Form(None),
    target_language: str = Form("en"),
    generate_video_flag: bool = Form(True),
    learning_mode: str = Form("beginner"),
    user_id: str = Form("default_user"),
):
    # Support JSON requests
    content_type = request.headers.get("content-type", "")
    if "application/json" in content_type:
        try:
            body = await request.json()
            if isinstance(body, dict):
                text = body.get("text", text)
                target_language = body.get("target_language", target_language)
                generate_video_flag = body.get("generate_video_flag", generate_video_flag)
                learning_mode = body.get("learning_mode", learning_mode)
                user_id = body.get("user_id", user_id)
        except Exception:
            pass

    # Ensure clean types
    if not isinstance(target_language, str) or not target_language.strip():
        target_language = "en"
    if not isinstance(learning_mode, str) or not learning_mode.strip():
        learning_mode = "beginner"
    if not isinstance(user_id, str) or not user_id.strip():
        user_id = "default_user"
    if not isinstance(text, str):
        text = None
    if isinstance(generate_video_flag, str):
        generate_video_flag = str(generate_video_flag).lower() in ("true", "1", "yes")
    elif not isinstance(generate_video_flag, bool):
        generate_video_flag = True
    """
    🚀 MAIN ENDPOINT: Complete content-to-video pipeline.

    Accepts: text, image (OCR), or PDF upload
    Returns: Video, audio, subtitles, scene data

    Pipeline: Input → Text → Scenes → Emotion → Translation → TTS → Video → Subtitles
    """
    job_id = generate_job_id()
    logger.info(f"[{job_id}] Starting full pipeline")

    # ── Step 1: Extract Text ────────────────────────────────
    content = ""
    file_content = ""
    input_type = "text"

    if file:
        file_bytes, file_input_type = await handle_uploaded_file(file)
        input_type = file_input_type

        if input_type == "image_ocr":
            result = await extract_text_from_image(file_bytes)
            raw_ocr = result["text"].strip()

            # If OCR extracted very little text (diagram labels, sparse text),
            # use the filename as primary topic context to prevent wrong content.
            filename_stem = ""
            if file.filename:
                import os as _os
                filename_stem = _os.path.splitext(file.filename)[0]
                # Replace underscores/hyphens with spaces, capitalise
                filename_stem = filename_stem.replace("_", " ").replace("-", " ").strip()

            if len(raw_ocr.split()) < 20 and filename_stem:
                # Very sparse OCR — treat filename as the main topic,
                # and append whatever OCR labels were found as supporting keywords.
                logger.info(
                    f"Sparse OCR ({len(raw_ocr.split())} words). "
                    f"Using filename hint: '{filename_stem}'"
                )
                file_content = filename_stem
                if raw_ocr:
                    file_content += f". Key labels found: {raw_ocr}"
            else:
                file_content = raw_ocr
        elif input_type == "pdf":
            result = await extract_text_from_pdf(file_bytes)
            file_content = result["text"]
        elif input_type == "pptx":
            result = await extract_text_from_pptx(file_bytes)
            file_content = result["text"]
        elif input_type == "docx":
            result = await extract_text_from_docx(file_bytes)
            file_content = result["text"]
        elif input_type == "audio":
            import os
            _, ext = os.path.splitext(file.filename)
            result = await extract_text_from_audio(file_bytes, ext)
            file_content = result["text"]
        elif input_type == "text_file":
            file_content = file_bytes.decode("utf-8")

    if file_content and file_content.strip():
        if text and text.strip():
            content = f"{text.strip()}\n\n[Attached Content from {file.filename}]:\n{file_content.strip()}"
        else:
            content = file_content.strip()
    elif text and text.strip():
        content = text.strip()
        input_type = "text"
    else:
        raise HTTPException(400, "Please provide either 'text' or upload a 'file'.")

    if not content.strip():
        raise HTTPException(400, "No text could be extracted from the input.")

    print(f"\n\U0001f680 [Job {job_id[:8]}] STARTING LESSON PIPELINE for '{content[:50]}...'", flush=True)
    _safe_print(f"  \u251c\u2500 [1/7] Extracted {len(content)} chars via {input_type}")

    # ── Step 1.05: Knowledge Base & Wikipedia Research ────
    kb_result = await enrich_with_knowledge_base(content)
    enriched_content = kb_result["enriched_text"]
    wiki_data = kb_result.get("wikipedia_data") or {}
    research_context = wiki_data.get("research_context", "")
    if kb_result["was_enriched"]:
        _safe_print(f"  \u251c\u2500 [1.1/7] Enriched with Knowledge Base ({kb_result['source']})")

    # ── Step 1.1 & 1.2: Content Filtering & Summarization ──────
    # For short topics/summaries (<1500 chars), pass straight through to save 2 LLM roundtrips & avoid rate limits
    if len(enriched_content) > 1500:
        filter_result = await filter_content(enriched_content)
        filtered_text = filter_result["filtered_text"]
        summary_result = await summarize_text(filtered_text)
        summarized_text = summary_result["summary"]
        _safe_print(f"  \u251c\u2500 [1.2/7] Summarized content ({summary_result['compression_ratio']*100:.0f}% compressed)")
    else:
        filter_result = {"model_used": "bypassed_short_topic", "filtered_text": enriched_content}
        summary_result = {"model_used": "bypassed_short_topic", "compression_ratio": 0.0, "summary": enriched_content}
        summarized_text = enriched_content
        _safe_print("  \u251c\u2500 [1.2/7] Fast-path: bypassed redundant filter/summarize")

    # ── Step 2: Generate Dynamic Scenes (Groq Director) ───
    _safe_print(f"  \u251c\u2500 [2/7] Generating Lesson Storyboard ({learning_mode} mode)...")
    language_name = SUPPORTED_LANGUAGES.get(target_language, "English")
    scenes = await generate_scenes(
        content=summarized_text,
        language=language_name,
        learning_mode=learning_mode,
        research_context=research_context,
    )
    total_scenes_cnt = scenes.get('total_scenes', len(scenes.get('scenes', [])))
    _safe_print(f"  \u251c\u2500 [2/7] Storyboard Ready: {total_scenes_cnt} scenes generated")

    # ── Step 3: Emotion Detection & Background Quiz Task ───
    # Launch quiz generation asynchronously so video rendering starts immediately!
    import asyncio as _asyncio
    quiz_task = _asyncio.create_task(
        generate_quiz_from_model(
            content=summarized_text,
            num_questions=5,
            difficulty="medium",
            language=language_name,
        )
    )
    scenes = await detect_scene_emotions(scenes)
    _safe_print("  \u251c\u2500 [3/7] Emotion analysis complete. Quiz generating in background...")

    # \u2500\u2500 Step 4: Translate (if not English) \u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500
    scenes["language"] = target_language
    scenes["lang_code"] = target_language
    if target_language != "en":
        _safe_print(f"  \u251c\u2500 [4/7] Translating narration to {language_name}...")
        scenes = await translate_scenes(scenes, target_language)

    # \u2500\u2500 Step 5: Generate TTS Audio \u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500
    _safe_print(f"  \u251c\u2500 [5/7] Synthesizing AI Audio Narration (Edge TTS)...")
    scenes = await generate_scene_audio(scenes, target_language)
    _safe_print(f"  \u251c\u2500 [5/7] Narration audio generated for all scenes")

    # ── Step 6: Generate Subtitles ──────────────────────────
    subtitle_result = await generate_subtitles(scenes)
    _safe_print(f"  \u251c\u2500 [6/7] Generated {subtitle_result['total_entries']} subtitle entries")

    # \u2500\u2500 Step 7: Generate Video \u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500
    video_result = None
    if generate_video_flag:
        _safe_print(f"  \u251c\u2500 [7/7] Rendering Animation & Video Frames (OpenCV + FFmpeg)...")
        video_result = await generate_video(scenes, lang_code=target_language)
        _safe_print(f"  \u251c\u2500 [7/7] Video rendering complete ({video_result['duration']}s duration in {video_result.get('render_time_s', 0)}s)")

        # ── Step 7.1: Save to history & return share info ───
        from services.s3_service import upload_video_to_s3
        from config import VIDEO_DIR

        local_vid_path = Path(video_result.get("filepath", VIDEO_DIR / video_result["filename"]))
        cloud_url = await upload_video_to_s3(local_vid_path, video_result["filename"])

        vid_record = await save_video_record(
            user_id=user_id,
            filename=video_result["filename"],
            title=scenes.get("title", "EduGenAI Video"),
            duration=video_result["duration"],
            scenes=video_result["total_scenes"],
            language=target_language,
            learning_mode=learning_mode,
            render_time=video_result.get("render_time_s", 0),
            video_url=cloud_url,
        )
        video_result["video_record_id"] = vid_record["id"]
        video_result["share_token"] = vid_record["share_token"]
        video_result["url"] = cloud_url if cloud_url.startswith("http") else f"http://127.0.0.1:8000/videos/{video_result['filename']}"
        video_result["video_url"] = video_result["url"]

    # ── Step 7.2: Generate Comprehensive Text Article ────
    scene_list = scenes.get("scenes", [])
    sections = []
    equations = []
    key_takeaways = []

    for i, s in enumerate(scene_list):
        s_title = s.get("title", f"Section {i+1}")
        s_narration = s.get("narration") or s.get("text", "")
        s_trans = s.get("transition_explanation", "")
        s_eq = s.get("equation", "")
        if s_eq and s_eq not in equations:
            equations.append(s_eq)

        sections.append({
            "section_id": i + 1,
            "title": s_title,
            "content": s_narration,
            "transition": s_trans,
            "equation": s_eq,
            "visual_concept": s.get("visual_description", ""),
        })
        if len(s_narration) > 10:
            key_takeaways.append(f"{s_title}: {s_narration}")

    # Build Markdown document
    article_title = scenes.get("title", content[:40] or "Educational Lesson")
    article_summary = scenes.get("summary", summarized_text[:200] or "")
    md_lines = [
        f"# {article_title}\n",
        f"**Overview:** {article_summary}\n",
    ]
    if wiki_data and wiki_data.get("extract"):
        md_lines.append(f"> 📖 **Factual Background (Wikipedia):** {wiki_data['extract']}\n")

    for sec in sections:
        md_lines.append(f"## {sec['section_id']}. {sec['title']}")
        if sec['transition']:
            md_lines.append(f"*Concept Context:* {sec['transition']}")
        md_lines.append(f"\n{sec['content']}\n")
        if sec['equation']:
            md_lines.append(f"**Key Formula:** `{sec['equation']}`\n")

    md_lines.append("## 📌 Key Takeaways & Summary Checklist")
    for t in key_takeaways:
        md_lines.append(f"- {t}")

    full_markdown_article = "\n".join(md_lines)

    text_article = {
        "title": article_title,
        "summary": article_summary,
        "full_markdown": full_markdown_article,
        "sections": sections,
        "equations": equations,
        "key_takeaways": key_takeaways,
        "wiki_extract": wiki_data.get("extract") if wiki_data else None,
        "wiki_url": wiki_data.get("url") if wiki_data else None,
    }

    # ── Wait for background quiz to finish (runs concurrently with video) ──
    try:
        quiz_data = await quiz_task
    except Exception as e:
        logger.warning("Background quiz generation failed: %s", e)
        quiz_data = {"questions": [], "total_questions": 0, "model_used": "fallback"}

    # ── Build Response ──────────────────────────────────────
    response = {
        "job_id": job_id,
        "status": "completed",
        "input_type": input_type,
        "input_length": len(content),
        "target_language": target_language,
        "scenes": scenes,
        "subtitle": subtitle_result,
        "quiz": quiz_data, # Added quiz data to response
        "article": text_article,
        "text_article": text_article,
        "knowledge_base": {
            "was_enriched": kb_result["was_enriched"],
            "source": kb_result["source"]
        },
        "sources": kb_result.get("sources", []),
        "wikipedia": wiki_data if wiki_data.get("was_found") else None,
        "models_used": {
            "filter": filter_result["model_used"],
            "summarizer": summary_result["model_used"],
            "quiz": quiz_data.get("model_used", "unknown")
        }
    }

    if video_result:
        response["video"] = video_result

    logger.info(f"[{job_id}] ✅ Pipeline complete with video and text study guide!")
    return response


@router.post("/text-only")
async def generate_from_text(
    request: Request,
    text: Optional[str] = Form(None),
    target_language: Optional[str] = Form(None),
    learning_mode: Optional[str] = Form(None),
):
    """
    Generate scenes from text input only (no video rendering).
    Faster — useful for previewing scenes before full generation.
    """
    target_language = target_language or "en"
    learning_mode = learning_mode or "beginner"

    content_type = request.headers.get("content-type", "")
    if "application/json" in content_type:
        try:
            body = await request.json()
            text = body.get("text", text)
            target_language = body.get("target_language", target_language)
            learning_mode = body.get("learning_mode", learning_mode)
        except Exception:
            pass

    if not text or not text.strip():
        raise HTTPException(400, "Please provide 'text'.")

    language_name = SUPPORTED_LANGUAGES.get(target_language, "English")
    scenes = await generate_scenes(text, language_name, learning_mode)
    scenes = await detect_scene_emotions(scenes)

    if target_language != "en":
        scenes = await translate_scenes(scenes, target_language)

    return {
        "status": "completed",
        "scenes": scenes,
        "target_language": target_language,
    }


@router.post("/ocr")
async def extract_text(
    file: UploadFile = File(...),
    language: str = Form("eng"),
):
    """
    Extract text from an image or PDF (OCR only, no generation).
    """
    file_bytes = await file.read()
    filename = file.filename.lower()

    if filename.endswith((".png", ".jpg", ".jpeg", ".bmp", ".tiff", ".webp")):
        result = await extract_text_from_image(file_bytes, language)
    elif filename.endswith(".pdf"):
        result = await extract_text_from_pdf(file_bytes)
    else:
        raise HTTPException(400, "Unsupported file format. Use image or PDF.")

    return {"status": "completed", "result": result}


@router.get("/languages")
async def list_languages():
    """List all supported output languages."""
    return {"languages": SUPPORTED_LANGUAGES}
