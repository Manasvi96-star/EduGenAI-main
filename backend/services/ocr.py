"""
EduGenAI - OCR Service
Extracts text from images (book pages, handwritten notes) and PDFs.

ML Algorithm: Tesseract 5 uses LSTM (Long Short-Term Memory) neural networks.
Pipeline: Image → Preprocessing → Character Segmentation → LSTM Recognition → Output Text
Fallback: If Tesseract is not installed, uses Groq vision model to describe the image.
"""
import io
import logging
import base64
import httpx
from pathlib import Path
from PIL import Image, ImageFilter, ImageEnhance
import fitz  # PyMuPDF

from config import TESSERACT_PATH, GROQ_API_KEY, GEMINI_API_KEY

logger = logging.getLogger(__name__)

# Check if Tesseract is available at startup
_TESSERACT_AVAILABLE = False
try:
    import pytesseract
    import shutil as _shutil
    if TESSERACT_PATH and (Path(TESSERACT_PATH).exists() or _shutil.which(TESSERACT_PATH)):
        pytesseract.pytesseract.tesseract_cmd = TESSERACT_PATH
    pytesseract.get_tesseract_version()
    _TESSERACT_AVAILABLE = True
    logger.info("Tesseract OCR is available.")
except Exception:
    logger.warning(
        "Tesseract OCR is NOT installed or not in PATH. "
        "Image uploads will use Groq vision model as fallback."
    )




def _is_dark_background(image: Image.Image) -> bool:
    """Returns True if the image has a predominantly dark background (e.g. space diagrams)."""
    gray = image.convert("L")
    import statistics
    pixels = list(gray.getdata())
    avg = statistics.mean(pixels)
    return avg < 100  # dark image


def preprocess_image(image: Image.Image, invert: bool = False) -> Image.Image:
    """
    Enhances image quality for better OCR accuracy.
    Handles both light-background (text on white) and dark-background (space/diagram) images.
    Steps: Grayscale → Optional Invert → Contrast boost → Sharpen → Binarize
    """
    # Convert to grayscale
    img = image.convert("L")

    # For dark-background images (like solar system diagrams),
    # invert so text becomes dark on light background for Tesseract
    if invert:
        from PIL import ImageOps
        img = ImageOps.invert(img)

    # Boost contrast (helps with faded text)
    enhancer = ImageEnhance.Contrast(img)
    img = enhancer.enhance(2.5)

    # Sharpen (helps with blurry photos)
    img = img.filter(ImageFilter.SHARPEN)

    # Binarize — use a gentler threshold to preserve labels on diagrams
    img = img.point(lambda x: 0 if x < 160 else 255, "1")

    return img


def _run_tesseract(processed_img, language: str) -> tuple[list, list]:
    """Run Tesseract and return (words, confidences) lists."""
    data = pytesseract.image_to_data(
        processed_img, lang=language, output_type=pytesseract.Output.DICT
    )
    words, confidences = [], []
    for i, word in enumerate(data["text"]):
        conf = int(data["conf"][i])
        if conf > 25 and word.strip():
            words.append(word)
            confidences.append(conf)
    return words, confidences


async def extract_text_from_image(image_bytes: bytes, language: str = "eng") -> dict:
    """
    Extract text from an image using Tesseract OCR.
    Automatically handles dark-background images (space diagrams, chalkboards)
    by trying both normal and inverted preprocessing, picking the better result.

    Args:
        image_bytes: Raw image bytes (from upload)
        language: Tesseract language code (eng, hin, tam, etc.)

    Returns:
        dict with extracted text and confidence score
    """
    if not _TESSERACT_AVAILABLE:
        # Tesseract not installed — use AI vision model
        logger.info("Tesseract unavailable. Using AI vision model for image content extraction.")
        return await _ai_vision_describe(image_bytes)

    try:
        image = Image.open(io.BytesIO(image_bytes))
        dark_bg = _is_dark_background(image)

        # Strategy 1: Normal preprocessing
        processed_normal = preprocess_image(image, invert=False)
        words_normal, confs_normal = _run_tesseract(processed_normal, language)

        # Strategy 2: Inverted preprocessing (for dark backgrounds)
        processed_inv = preprocess_image(image, invert=True)
        words_inv, confs_inv = _run_tesseract(processed_inv, language)

        # Pick whichever strategy extracted more words
        if len(words_inv) > len(words_normal):
            words, confidences = words_inv, confs_inv
            strategy = "inverted (dark-background)"
        else:
            words, confidences = words_normal, confs_normal
            strategy = "normal"

        # If Tesseract extracted very few or no words on a diagram/image, fall back to AI vision
        if len(words) < 5:
            logger.info(f"Tesseract extracted only {len(words)} words. Falling back to AI vision model.")
            return await _ai_vision_describe(image_bytes)

        text = " ".join(words)
        avg_confidence = sum(confidences) / len(confidences) if confidences else 0

        logger.info(
            f"OCR extracted {len(words)} words via '{strategy}' strategy, "
            f"avg confidence: {avg_confidence:.1f}%, dark_bg={dark_bg}"
        )

        return {
            "text": text,
            "word_count": len(words),
            "confidence": round(avg_confidence, 2),
            "language": language,
            "strategy": strategy,
        }
    except Exception as e:
        logger.error(f"Tesseract OCR failed: {e}. Trying AI vision fallback.")
        return await _ai_vision_describe(image_bytes)


async def _ai_vision_describe(image_bytes: bytes) -> dict:
    """
    Multimodal Vision Fallback:
    Extracts complete text, labels, facts, and educational concepts from images/diagrams.
    Tries Gemini Multimodal Vision first (via GEMINI_API_KEY), then Groq Vision models.
    """
    image = Image.open(io.BytesIO(image_bytes))
    buf = io.BytesIO()
    image.convert("RGB").save(buf, format="JPEG", quality=85)
    b64_image = base64.b64encode(buf.getvalue()).decode("utf-8")

    prompt = (
        "You are an educational content extractor. "
        "Carefully read and describe ALL text, labels, concepts, "
        "diagrams, and educational content visible in this image. "
        "List every label, heading, planet, fact, and key concept you can see. "
        "Be thorough and specific — this will be used to generate an educational video."
    )

    # 1. Primary: Gemini Vision via Generative Language API
    if GEMINI_API_KEY:
        gemini_models = ["gemini-3-flash-preview", "gemini-3.5-flash", "gemini-flash-latest"]
        for g_model in gemini_models:
            try:
                logger.info(f"Trying Gemini vision model: {g_model}")
                url = f"https://generativelanguage.googleapis.com/v1beta/models/{g_model}:generateContent?key={GEMINI_API_KEY}"
                body = {
                    "contents": [{
                        "parts": [
                            {"inline_data": {"mime_type": "image/jpeg", "data": b64_image}},
                            {"text": prompt}
                        ]
                    }]
                }
                async with httpx.AsyncClient(timeout=30.0) as client:
                    res = await client.post(url, json=body)
                    if res.status_code == 200:
                        data = res.json()
                        candidates = data.get("candidates", [])
                        if candidates:
                            parts = candidates[0].get("content", {}).get("parts", [])
                            if parts and "text" in parts[0]:
                                description = parts[0]["text"].strip()
                                word_count = len(description.split())
                                logger.info(f"Gemini vision ({g_model}) extracted {word_count} words from image.")
                                return {
                                    "text": description,
                                    "word_count": word_count,
                                    "confidence": 98.0,
                                    "language": "eng",
                                    "strategy": f"gemini_vision_{g_model}",
                                }
                    else:
                        logger.warning(f"Gemini vision model {g_model} returned {res.status_code}: {res.text[:100]}")
            except Exception as g_err:
                logger.warning(f"Gemini vision attempt with {g_model} failed: {g_err}")

    # 2. Secondary fallback: Groq Vision
    if GROQ_API_KEY:
        try:
            from groq import AsyncGroq
            client = AsyncGroq(api_key=GROQ_API_KEY)
            groq_models = [
                "meta-llama/llama-4-maverick-17b-128e-instruct-fp8",
                "llama-3.2-90b-vision-preview",
                "llama-3.2-11b-vision-preview",
            ]
            for model_id in groq_models:
                try:
                    logger.info(f"Trying Groq vision model: {model_id}")
                    response = await client.chat.completions.create(
                        model=model_id,
                        messages=[{
                            "role": "user",
                            "content": [
                                {"type": "image_url", "image_url": {"url": f"data:image/jpeg;base64,{b64_image}"}},
                                {"type": "text", "text": prompt},
                            ],
                        }],
                        max_tokens=1024,
                        temperature=0.1,
                    )
                    description = response.choices[0].message.content.strip()
                    word_count = len(description.split())
                    logger.info(f"Groq vision ({model_id}) extracted {word_count} words.")
                    return {
                        "text": description,
                        "word_count": word_count,
                        "confidence": 95.0,
                        "language": "eng",
                        "strategy": f"groq_vision_{model_id}",
                    }
                except Exception as g_err:
                    logger.warning(f"Groq model {model_id} failed: {g_err}")
        except Exception as groq_init_err:
            logger.warning(f"Groq client init failed: {groq_init_err}")

    raise RuntimeError("Image content extraction failed: No vision model was able to process the image.")


async def extract_text_from_pdf(pdf_bytes: bytes) -> dict:
    """
    Extract text from a PDF document.
    Uses PyMuPDF for digital PDFs, falls back to OCR for scanned PDFs.

    Returns:
        dict with extracted text, page count, and method used
    """
    try:
        doc = fitz.open(stream=pdf_bytes, filetype="pdf")
        all_text = []
        method = "digital"

        for page_num in range(len(doc)):
            page = doc[page_num]
            text = page.get_text("text").strip()

            if text:
                # Digital PDF — text is embedded
                all_text.append(f"--- Page {page_num + 1} ---\n{text}")
            else:
                # Scanned PDF — fall back to OCR
                method = "ocr"
                pix = page.get_pixmap(dpi=300)
                img_bytes = pix.tobytes("png")
                result = await extract_text_from_image(img_bytes)
                all_text.append(f"--- Page {page_num + 1} ---\n{result['text']}")

        page_count = len(doc)
        doc.close()
        combined = "\n\n".join(all_text)

        logger.info(f"PDF extracted {page_count} pages using {method} method")

        return {
            "text": combined,
            "page_count": page_count,
            "method": method,
            "word_count": len(combined.split()),
        }
    except Exception as e:
        logger.error(f"PDF extraction failed: {e}")
        raise RuntimeError(f"PDF extraction failed: {str(e)}")
