"""Interface abstraite de fournisseur LLM.

- `openai_compatible` / `ollama` : toute API /chat/completions de type OpenAI (Ollama, vLLM, LM Studio…).
- `none` : aucun LLM ; l'orchestrateur utilise l'analyseur d'intentions à règles.
- Les tests injectent un `FakeLLM` (voir tests/).

Le LLM ne calcule jamais : il planifie (choix d'outils) et reformule des faits déjà calculés.
"""

from __future__ import annotations

import json
import logging
import re
from abc import ABC, abstractmethod
from typing import Any

import httpx

from app.core.config import get_settings

logger = logging.getLogger("geoagent.llm")


class LLMUnavailable(RuntimeError):
    pass


class LLMProvider(ABC):
    name = "abstract"
    model = ""

    @abstractmethod
    def complete_json(self, system: str, user: str) -> dict[str, Any]:
        """Renvoie un objet JSON ; lève LLMUnavailable en cas d'échec."""

    def complete_text(self, system: str, user: str) -> str:
        data = self.complete_json(system + '\nRéponds en JSON : {"text": "..."}', user)
        return str(data.get("text", ""))


_THINK = re.compile(r"<think>.*?</think>", re.DOTALL)


def parse_json_block(content: str) -> dict[str, Any]:
    content = _THINK.sub("", content).strip()
    if content.startswith("```"):
        content = re.sub(r"^```(?:json)?\s*|\s*```$", "", content, flags=re.DOTALL)
    start, end = content.find("{"), content.rfind("}")
    if start < 0 or end < start:
        raise LLMUnavailable("Réponse du modèle sans JSON exploitable.")
    try:
        data = json.loads(content[start:end + 1])
    except json.JSONDecodeError as exc:
        raise LLMUnavailable("JSON invalide renvoyé par le modèle.") from exc
    if not isinstance(data, dict):
        raise LLMUnavailable("Objet JSON attendu.")
    return data


class OpenAICompatibleProvider(LLMProvider):
    name = "openai_compatible"

    def __init__(self, base_url: str, model: str, api_key: str = "", timeout_s: float = 120.0,
                 temperature: float = 0.0) -> None:
        self.base_url = base_url.rstrip("/")
        self.model = model
        self._key = api_key
        self._timeout = timeout_s
        self._temperature = temperature

    def complete_json(self, system: str, user: str) -> dict[str, Any]:
        headers = {"Content-Type": "application/json"}
        if self._key:
            headers["Authorization"] = f"Bearer {self._key}"
        body = {
            "model": self.model,
            "temperature": self._temperature,
            "response_format": {"type": "json_object"},
            "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}],
        }
        try:
            resp = httpx.post(f"{self.base_url}/chat/completions", json=body, headers=headers, timeout=self._timeout)
            resp.raise_for_status()
            content = resp.json()["choices"][0]["message"]["content"] or ""
        except (httpx.HTTPError, KeyError, IndexError, ValueError) as exc:
            logger.warning("LLM indisponible : %s", type(exc).__name__)
            raise LLMUnavailable(f"Modèle {self.model} indisponible ({type(exc).__name__}).") from exc
        return parse_json_block(content)

    def ping(self) -> bool:
        try:
            resp = httpx.get(f"{self.base_url}/models", timeout=3)
            return resp.status_code == 200
        except httpx.HTTPError:
            return False


_override: LLMProvider | None = None
_override_set = False


def set_llm_override(provider: LLMProvider | None) -> None:
    """Injection pour les tests (None = mode sans LLM)."""
    global _override, _override_set
    _override, _override_set = provider, True


def clear_llm_override() -> None:
    global _override, _override_set
    _override, _override_set = None, False


def get_llm() -> LLMProvider | None:
    if _override_set:
        return _override
    s = get_settings()
    if s.llm_provider in {"ollama", "openai_compatible"}:
        return OpenAICompatibleProvider(s.llm_base_url, s.llm_model, s.llm_api_key, s.llm_timeout_s,
                                        s.llm_temperature)
    return None
