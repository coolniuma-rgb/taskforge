from __future__ import annotations

import json
import os
import re
import urllib.error
import urllib.request
from dataclasses import dataclass
from pathlib import Path
from typing import Any


def load_dotenv(env_path: Path) -> None:
    """Minimal zero-dependency .env loader."""
    if not env_path.exists():
        return
    for raw_line in env_path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.strip()
        value = value.strip().strip('"').strip("'")
        if key and key not in os.environ:
            os.environ[key] = value


@dataclass
class LLMResponse:
    content: str
    reasoning: str
    model: str
    prompt_tokens: int
    completion_tokens: int
    total_tokens: int


class DeepSeekClient:
    """Zero-dependency OpenAI-compatible client for DeepSeek API."""

    def __init__(self, project_root: Path) -> None:
        load_dotenv(project_root / ".env")
        self.api_key = os.environ.get("DEEPSEEK_API_KEY", "").strip()
        self.base_url = os.environ.get("DEEPSEEK_BASE_URL", "https://api.deepseek.com").rstrip("/")
        self.chat_model = os.environ.get("DEEPSEEK_CHAT_MODEL", "deepseek-chat")
        self.reasoner_model = os.environ.get("DEEPSEEK_REASONER_MODEL", "deepseek-reasoner")

    def resolve_model(self, tier: str) -> str:
        if tier == "reasoner":
            return self.reasoner_model
        if tier == "chat":
            return self.chat_model
        return tier

    def chat(
        self,
        messages: list[dict[str, str]],
        tier: str = "chat",
        temperature: float = 0.2,
        timeout: int = 360,
        json_mode: bool = False,
    ) -> LLMResponse:
        if not self.api_key:
            raise RuntimeError(
                "DEEPSEEK_API_KEY is not set. Create .env from .env.example or export DEEPSEEK_API_KEY."
            )

        model = self.resolve_model(tier)
        payload: dict[str, Any] = {
            "model": model,
            "messages": messages,
        }
        # deepseek-reasoner ignores/restricts temperature and response_format in some versions
        if "reasoner" not in model:
            payload["temperature"] = temperature
            if json_mode:
                payload["response_format"] = {"type": "json_object"}

        url = f"{self.base_url}/chat/completions"
        data = json.dumps(payload).encode("utf-8")
        req = urllib.request.Request(
            url,
            data=data,
            headers={
                "Content-Type": "application/json",
                "Authorization": f"Bearer {self.api_key}",
            },
            method="POST",
        )

        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                body = json.loads(resp.read().decode("utf-8"))
        except urllib.error.HTTPError as e:
            err_body = e.read().decode("utf-8", errors="replace")
            raise RuntimeError(f"DeepSeek API HTTP {e.code}: {err_body}") from e
        except urllib.error.URLError as e:
            raise RuntimeError(f"DeepSeek API network error: {e}") from e

        choice = body["choices"][0]["message"]
        usage = body.get("usage", {})
        return LLMResponse(
            content=choice.get("content") or "",
            reasoning=choice.get("reasoning_content") or "",
            model=body.get("model", model),
            prompt_tokens=int(usage.get("prompt_tokens", 0)),
            completion_tokens=int(usage.get("completion_tokens", 0)),
            total_tokens=int(usage.get("total_tokens", 0)),
        )


def extract_json_block(text: str) -> dict[str, Any]:
    """Extract a JSON object from raw text or fenced ```json blocks."""
    text = text.strip()
    try:
        parsed = json.loads(text)
        if isinstance(parsed, dict):
            return parsed
    except json.JSONDecodeError:
        pass

    fenced = re.findall(r"```(?:json)?\s*(\{.*?\})\s*```", text, flags=re.DOTALL)
    for block in fenced:
        try:
            parsed = json.loads(block)
            if isinstance(parsed, dict):
                return parsed
        except json.JSONDecodeError:
            continue

    start = text.find("{")
    end = text.rfind("}")
    if start != -1 and end != -1 and end > start:
        try:
            parsed = json.loads(text[start : end + 1])
            if isinstance(parsed, dict):
                return parsed
        except json.JSONDecodeError:
            pass

    raise ValueError("Could not parse valid JSON object from DeepSeek response.")
