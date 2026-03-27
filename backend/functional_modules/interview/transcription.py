"""
Audio Transcription Module.

Uses OpenAI Whisper API (cloud) for speech-to-text.
No local model or FFmpeg required.
"""

import os
import tempfile


def transcribe_audio(audio_bytes, filename="recording.webm"):
    """
    Transcribe audio bytes using OpenAI Whisper API.

    Args:
        audio_bytes: Raw audio file bytes (webm, mp3, wav, etc.)
        filename: Original filename for format detection.

    Returns:
        dict: { "text": str, "source": "whisper_api"|"fallback", "duration": float|None }
    """
    try:
        from openai import OpenAI

        key = os.getenv("OPENAI_API_KEY", "")
        if not key or key.startswith("sk-placeholder"):
            raise ValueError("No valid OpenAI API key")

        client = OpenAI(api_key=key)

        # Write audio bytes to a temp file (Whisper API needs a file)
        suffix = os.path.splitext(filename)[1] or ".webm"
        with tempfile.NamedTemporaryFile(suffix=suffix, delete=False) as tmp:
            tmp.write(audio_bytes)
            tmp_path = tmp.name

        try:
            with open(tmp_path, "rb") as audio_file:
                result = client.audio.transcriptions.create(
                    model="whisper-1",
                    file=audio_file,
                    response_format="verbose_json",
                )

            text = result.text.strip() if hasattr(result, "text") else str(result).strip()
            duration = getattr(result, "duration", None)

            if not text:
                text = "No speech detected in recording."

            return {
                "text": text,
                "source": "whisper_api",
                "duration": duration,
            }
        finally:
            # Clean up temp file
            try:
                os.unlink(tmp_path)
            except OSError:
                pass

    except Exception as e:
        print(f"Whisper API transcription failed: {e}")
        return {
            "text": "[Transcription unavailable - manual review required]",
            "source": "fallback",
            "duration": None,
        }
