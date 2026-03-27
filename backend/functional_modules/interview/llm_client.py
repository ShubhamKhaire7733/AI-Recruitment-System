"""
Gemini LLM Client — central AI interface for the interview engine.

Replaces all OpenAI calls with Google Gemini 1.5 Flash (free tier).
Provides call_llm() for raw text and call_llm_json() for parsed JSON.
"""

import os
import json
import logging

logger = logging.getLogger(__name__)

_model = None


def _get_model():
    """Lazy-init the Gemini generative model."""
    global _model
    if _model is not None:
        return _model

    try:
        import google.generativeai as genai

        key = os.getenv("GEMINI_API_KEY", "")
        if not key:
            logger.warning("GEMINI_API_KEY not set - LLM features will be unavailable")
            return None

        genai.configure(api_key=key)
        _model = genai.GenerativeModel("gemini-1.5-flash")
        logger.info("Gemini model initialized successfully")
        return _model
    except ImportError:
        logger.error("google-generativeai package not installed")
        return None
    except Exception as e:
        logger.error("Failed to initialize Gemini: %s", e)
        return None


def call_llm(prompt, temperature=0.7):
    """
    Send a prompt to Gemini and return the raw text response.
    Returns None on failure.
    """
    model = _get_model()
    if model is None:
        return None

    try:
        response = model.generate_content(
            prompt,
            generation_config={"temperature": temperature, "max_output_tokens": 1024},
        )
        text = response.text.strip()
        logger.info("Gemini call succeeded (%d chars)", len(text))
        return text
    except Exception as e:
        logger.error("Gemini call failed: %s", e)
        return None


def call_llm_json(prompt, temperature=0.3):
    """
    Send a prompt to Gemini and parse the response as JSON.
    Strips markdown code fences if present.
    Returns parsed dict/list or None on failure.
    """
    raw = call_llm(prompt, temperature=temperature)
    if raw is None:
        return None

    try:
        # Strip markdown code fences
        text = raw.strip()
        if text.startswith("```"):
            text = text.split("\n", 1)[1]
            if text.endswith("```"):
                text = text[:-3]
            text = text.strip()
        # Remove leading "json" language tag if present
        if text.startswith("json"):
            text = text[4:].strip()

        return json.loads(text)
    except (json.JSONDecodeError, ValueError) as e:
        logger.warning("Failed to parse Gemini JSON response: %s | Raw: %s", e, raw[:200])
        return None
