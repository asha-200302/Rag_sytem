import os
from dotenv import load_dotenv
import google.generativeai as genai
from typing import Optional

load_dotenv()
API_KEY = os.environ.get('GOOGLE_API_KEY')
MODEL_NAME = os.environ.get('GENAI_MODEL', 'gemini-1.5-flash')

if API_KEY:
    genai.configure(api_key=API_KEY)
    # Lazily create model objects when needed; keep the preferred name
    model = None
    PREFERRED_MODEL_NAME = MODEL_NAME
else:
    model = None


def has_model() -> bool:
    # Consider the model available if an API key is configured; actual
    # model instances are created lazily when generating text.
    return bool(API_KEY)


def generate_text(prompt: str, temperature: float = 0.2, max_output_tokens: int = 600) -> str:
    if not has_model():
        raise RuntimeError('No LLM configured. Set GOOGLE_API_KEY in the environment.')
    # Try generating with the configured model name and a few fallbacks.
    model_candidates = [PREFERRED_MODEL_NAME, "text-bison-001", "text-bison", "models/text-bison-001", "gemini-1.0"]
    response = None
    last_exc: Optional[Exception] = None
    for mname in model_candidates:
        try:
            m = genai.GenerativeModel(mname)
        except Exception as exc:
            last_exc = exc
            continue
        try:
            # Prefer generate_content if available
            if hasattr(m, "generate_content"):
                response = m.generate_content(prompt)
            elif hasattr(m, "generate"):
                response = m.generate(prompt=prompt)
            elif hasattr(m, "generate_text"):
                response = m.generate_text(prompt)
            else:
                last_exc = RuntimeError("Model object has no generate method")
                continue
            # If we got here without exception, break and use `response`
            if response is not None:
                break
        except Exception as exc:
            last_exc = exc
            response = None
            continue

    if response is None:
        raise last_exc or RuntimeError("LLM call failed with unknown error")

    # Normalize response shapes
    text = None
    if hasattr(response, "text"):
        text = getattr(response, "text")
    elif isinstance(response, dict):
        if "candidates" in response and response["candidates"]:
            cand = response["candidates"][0]
            if isinstance(cand, dict):
                text = cand.get("content") or cand.get("text")
            elif isinstance(cand, str):
                text = cand
        elif "output" in response and response["output"]:
            out0 = response["output"][0]
            if isinstance(out0, dict):
                text = out0.get("content") or out0.get("text")
            elif isinstance(out0, str):
                text = out0
        else:
            text = response.get("text") or response.get("content")
    else:
        try:
            text = str(response)
        except Exception:
            text = None

    if not text:
        raise RuntimeError(f"Unable to extract text from LLM response: {type(response)}")

    return text


def safe_generate(prompt: str, fallback_chunks: list[dict]) -> dict:
    try:
        text = generate_text(prompt)
        if not text or len(text.strip()) == 0:
            raise RuntimeError('Empty LLM response')
        return {
            'reply': text,
            'fallback': False,
            'raw_chunks': None,
        }
    except Exception as exc:
        # Provide a readable fallback reply from retrieved chunks when no LLM is configured.
        fallback_text = ""
        if fallback_chunks:
            fallback_text = "\n\n".join(
                f"{chunk['doc_name']} | page {chunk['page_number']} | chunk {chunk['chunk_index']}\n{chunk['text']}"
                for chunk in fallback_chunks[:2]
            )
        else:
            fallback_text = "No retrieved content available."

        return {
            'reply': fallback_text,
            'fallback': True,
            'error': str(exc),
            'raw_chunks': fallback_chunks[:5],
        }
