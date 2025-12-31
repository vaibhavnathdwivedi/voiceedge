from __future__ import annotations

import os
from typing import AsyncGenerator

import google.generativeai as genai


async def stream_gemini_response(
    prompt: str,
    persona_context: str,
) -> AsyncGenerator[str, None]:
    api_key = os.getenv("GEMINI_API_KEY", "")
    if not api_key:
        yield "[Gemini API key missing]"
        return

    genai.configure(api_key=api_key)
    model = genai.GenerativeModel("gemini-1.5-flash")

    content = f"Persona Context: {persona_context}\n\nUser: {prompt}\nAI:" 

    resp = model.generate_content(content, stream=True)
    for chunk in resp:
        text = getattr(chunk, "text", None)
        if text:
            yield str(text)
