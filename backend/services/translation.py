"""
EduGenAI - Translation Service
Translates text between languages using Google Translate (free, no API key needed).

ML Algorithm: Neural Machine Translation (NMT) using Transformer encoder-decoder.
Google Translate uses a sequence-to-sequence model with attention mechanism
to translate between language pairs.
"""
import asyncio
import logging
from deep_translator import GoogleTranslator

from config import SUPPORTED_LANGUAGES

logger = logging.getLogger(__name__)

# Language code mapping: our codes → Google Translate codes
LANG_MAP = {
    "en": "en",
    "hi": "hi",
    "ta": "ta",
    "te": "te",
    "ml": "ml",
    "kn": "kn",
    "bn": "bn",
    "mr": "mr",
    "gu": "gu",
    "pa": "pa",
    "ur": "ur",
    "fr": "fr",
    "es": "es",
    "de": "de",
    "ja": "ja",
    "zh-cn": "zh-CN",
    "ar": "ar",
    "ko": "ko",
    "pt": "pt",
    "ru": "ru",
}


import re
from typing import Optional

# Script Unicode ranges for language verification
_SCRIPT_REGEXES = {
    "kn": re.compile(r"[\u0C80-\u0CFF]"),
    "hi": re.compile(r"[\u0900-\u097F]"),
    "mr": re.compile(r"[\u0900-\u097F]"),
    "sa": re.compile(r"[\u0900-\u097F]"),
    "ta": re.compile(r"[\u0B80-\u0BFF]"),
    "te": re.compile(r"[\u0C00-\u0C7F]"),
    "ml": re.compile(r"[\u0D00-\u0D7F]"),
    "bn": re.compile(r"[\u0980-\u09FF]"),
    "as": re.compile(r"[\u0980-\u09FF]"),
    "gu": re.compile(r"[\u0A80-\u0AFF]"),
    "pa": re.compile(r"[\u0A00-\u0A7F]"),
    "ur": re.compile(r"[\u0600-\u06FF\u0750-\u077F\uFB50-\uFDFF]"),
    "ar": re.compile(r"[\u0600-\u06FF\u0750-\u077F\uFB50-\uFDFF]"),
    "ja": re.compile(r"[\u3040-\u30FF\u4E00-\u9FFF]"),
    "zh-cn": re.compile(r"[\u4E00-\u9FFF]"),
    "zh": re.compile(r"[\u4E00-\u9FFF]"),
    "ko": re.compile(r"[\uAC00-\uD7AF]"),
    "ru": re.compile(r"[\u0400-\u04FF]"),
}


def _is_already_target_language(text: str, target_lang: str) -> bool:
    """Check if the text is already written in the target language script."""
    regex = _SCRIPT_REGEXES.get(target_lang.lower())
    if not regex:
        return False
    # If there are at least 3 script characters, it's already in the target language
    matches = regex.findall(text)
    return len(matches) >= 3


def _is_error_response(translated: str) -> bool:
    """Check if the translation output is actually a Google 500 error page / message."""
    if not translated or not str(translated).strip():
        return True
    t_lower = translated.lower()
    error_signatures = (
        "error 500", "500 (server error)", "that's an error",
        "please try again later", "that's all we know", "<html", "<!doctype",
        "error 4", "error 5", "server error!!", "unusual traffic",
    )
    return any(sig in t_lower for sig in error_signatures)


async def _translate_via_llm(text: str, target_lang_name: str) -> Optional[str]:
    """Fallback translator using Groq / Gemini LLM if Google Translate is unavailable or rate-limited."""
    try:
        from services.llm import _call_llm
        prompt = (
            f"Translate the following educational text into natural, accurate {target_lang_name}.\n"
            f"Preserve technical terms, numbers, and formulas. Return ONLY the translation, nothing else.\n\n"
            f"Text to translate:\n{text}"
        )
        res = await _call_llm(
            messages=[
                {"role": "system", "content": f"You are an expert educational translator specializing in {target_lang_name}."},
                {"role": "user", "content": prompt},
            ],
            max_tokens=1000,
            temperature=0.2,
            is_json=False,
        )
        cleaned = (res or "").strip()
        if cleaned and not _is_error_response(cleaned):
            return cleaned
    except Exception as e:
        logger.warning("LLM translation fallback failed: %s", e)
    return None


async def translate_text(
    text: str,
    target_lang: str,
    source_lang: str = "auto",
) -> dict:
    """
    Translate text to the target language.
    Validates output to prevent Google 500 error strings from corrupting narration.
    """
    text_str = str(text or "").strip()
    if not text_str:
        return {
            "original": "",
            "translated": "",
            "source_lang": source_lang,
            "target_lang": target_lang,
            "was_translated": False,
        }

    lang_name = SUPPORTED_LANGUAGES.get(target_lang, target_lang)

    # 1. If target is English or already in target language script, return immediately
    if target_lang == "en" and source_lang in ("en", "auto"):
        return {
            "original": text_str,
            "translated": text_str,
            "source_lang": "en",
            "target_lang": "en",
            "was_translated": False,
        }

    if _is_already_target_language(text_str, target_lang):
        logger.info("Text is already in target script (%s), skipping translation", target_lang)
        return {
            "original": text_str,
            "translated": text_str,
            "source_lang": target_lang,
            "target_lang": target_lang,
            "target_language_name": lang_name,
            "was_translated": False,
        }

    # 2. Try Google Translate
    translated = ""
    try:
        src = LANG_MAP.get(source_lang, "auto")
        tgt = LANG_MAP.get(target_lang, target_lang)

        max_chunk = 4500
        if len(text_str) <= max_chunk:
            res = GoogleTranslator(source=src, target=tgt).translate(text_str)
            if res and not _is_error_response(res):
                translated = res
        else:
            chunks = _split_text(text_str, max_chunk)
            translated_chunks = []
            for chunk in chunks:
                await asyncio.sleep(0.2)  # respect Google rate limit
                t = GoogleTranslator(source=src, target=tgt).translate(chunk)
                if t and not _is_error_response(t):
                    translated_chunks.append(t)
                else:
                    raise RuntimeError("Chunk translation returned error signature")
            translated = " ".join(translated_chunks)
    except Exception as e:
        logger.warning("Google Translate failed or returned error page: %s", e)

    # 3. If Google Translate failed or returned error string, fallback to LLM
    if not translated or _is_error_response(translated):
        logger.info("Using LLM translation fallback for %s...", lang_name)
        llm_trans = await _translate_via_llm(text_str, lang_name)
        if llm_trans:
            translated = llm_trans
        else:
            # Fallback to original text rather than corrupting with error text
            logger.warning("Translation fallback failed, retaining original text")
            translated = text_str

    return {
        "original": text_str,
        "translated": translated,
        "source_lang": source_lang,
        "target_lang": target_lang,
        "target_language_name": lang_name,
        "was_translated": True,
    }


async def translate_scenes(scenes: dict, target_lang: str) -> dict:
    """
    Translate all narration text and titles in scene data to the target language efficiently.
    Visual descriptions stay in English for the video generator.
    """
    if target_lang == "en":
        return scenes

    try:
        scene_list = scenes.get("scenes", [])
        if not scene_list:
            return scenes

        lang_name = SUPPORTED_LANGUAGES.get(target_lang, target_lang)
        src = "auto"
        tgt = LANG_MAP.get(target_lang, target_lang)

        # Collect all texts to translate
        texts_to_translate = []
        mapping = []

        if scenes.get("title"):
            texts_to_translate.append(scenes["title"])
            mapping.append(("main", "title", None))

        for idx, s in enumerate(scene_list):
            if s.get("title"):
                texts_to_translate.append(s["title"])
                mapping.append(("scene", "title", idx))
            if s.get("narration"):
                texts_to_translate.append(s["narration"])
                mapping.append(("scene", "narration", idx))

        translated_results = []

        # 1. Attempt single joined translation via GoogleTranslator (1 HTTP request, fast & no rate-limit)
        try:
            separator = "\n###\n"
            combined_text = separator.join(texts_to_translate)
            translator = GoogleTranslator(source=src, target=tgt)
            combined_res = translator.translate(combined_text)
            if combined_res and not _is_error_response(combined_res):
                parts = [p.strip() for p in combined_res.split("###")]
                if len(parts) == len(texts_to_translate):
                    translated_results = parts
            if not translated_results:
                batch_res = translator.translate_batch(texts_to_translate)
                if batch_res and len(batch_res) == len(texts_to_translate) and not any(_is_error_response(r or "") for r in batch_res):
                    translated_results = [r or "" for r in batch_res]
        except Exception as e:
            logger.warning("Batch Google translation error: %s", e)

        # 2. Fallback to single batch LLM translation if Google fails
        if not translated_results or len(translated_results) != len(texts_to_translate):
            logger.info("Using single LLM batch translation for %d lines into %s...", len(texts_to_translate), lang_name)
            try:
                from services.llm import _call_llm
                numbered_input = "\n".join([f"{i+1}. {t}" for i, t in enumerate(texts_to_translate)])
                prompt = (
                    f"Translate the following numbered educational sentences into natural, clear {lang_name}.\n"
                    f"Maintain the exact numbering format ('1. ...', '2. ...'). Preserve technical terms, numbers, and proper names.\n\n"
                    f"{numbered_input}"
                )
                llm_out = await _call_llm(
                    messages=[
                        {"role": "system", "content": f"You are a master translator translating into {lang_name}."},
                        {"role": "user", "content": prompt}
                    ],
                    max_tokens=2000,
                    temperature=0.2,
                    is_json=False
                )
                # Parse numbered lines
                lines = [l.strip() for l in (llm_out or "").split("\n") if l.strip()]
                parsed = []
                for l in lines:
                    cleaned_line = re.sub(r"^\d+[\.\)]\s*", "", l).strip()
                    if cleaned_line:
                        parsed.append(cleaned_line)
                if len(parsed) == len(texts_to_translate):
                    translated_results = parsed
                else:
                    # Fallback individual calls if line count didn't match
                    coros = [translate_text(t, target_lang) for t in texts_to_translate]
                    res_objs = await asyncio.gather(*coros)
                    translated_results = [r["translated"] for r in res_objs]
            except Exception as llm_err:
                logger.warning("LLM batch translation failed: %s", llm_err)
                coros = [translate_text(t, target_lang) for t in texts_to_translate]
                res_objs = await asyncio.gather(*coros)
                translated_results = [r["translated"] for r in res_objs]

        # Apply translated results
        for (kind, field, idx), trans_text in zip(mapping, translated_results):
            if kind == "main":
                scenes["original_title"] = scenes.get("title", "")
                scenes["title"] = trans_text
            elif kind == "scene" and idx is not None:
                s = scene_list[idx]
                if field == "title":
                    s["original_title"] = s.get("title", "")
                    s["title"] = trans_text
                elif field == "narration":
                    s["original_narration"] = s.get("narration", "")
                    s["narration"] = trans_text

        logger.info(f"✅ Translated all {len(scene_list)} scenes to {lang_name} successfully")
        return scenes

    except Exception as e:
        logger.error(f"Scene translation failed: {e}")
        return scenes


def _split_text(text: str, max_length: int) -> list[str]:
    """Split text into chunks at sentence boundaries."""
    sentences = text.replace(". ", ".\n").split("\n")
    chunks = []
    current = ""

    for sentence in sentences:
        if len(current) + len(sentence) < max_length:
            current += sentence + " "
        else:
            if current.strip():
                chunks.append(current.strip())
            current = sentence + " "

    if current.strip():
        chunks.append(current.strip())

    return chunks
