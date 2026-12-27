"""Perguntas sobre imagens a um modelo local, pelo Ollama."""

import base64
import json
from collections.abc import Sequence

import requests

from instabot.integrations.ffmpeg import ToolMissingError

MODEL = "qwen3.5:4b"
# Endereço fixo desta máquina: os quadros dos vídeos não saem dela.
_URL = "http://127.0.0.1:11434/api/chat"
_TIMEOUT_S = 180


class VisionError(Exception):
    """O modelo falhou ou deu uma resposta inválida."""


class Vision:
    def ask(self, prompt: str, images: Sequence[bytes], schema: dict) -> dict:
        """Envia as imagens e a pergunta; devolve a resposta no formato do schema."""
        body = {
            "model": MODEL,
            "messages": [
                {"role": "user", "content": prompt, "images": [base64.b64encode(i).decode() for i in images]}
            ],
            "format": schema,
            "think": False,
            "stream": False,
            # Temperatura zero: o mesmo vídeo deve receber sempre a mesma resposta.
            "options": {"temperature": 0, "num_ctx": 8192, "num_predict": 600},
        }
        try:
            response = requests.post(_URL, json=body, timeout=_TIMEOUT_S)
        except requests.ConnectionError as err:
            raise ToolMissingError("O Ollama não está rodando. Inicie-o com: ollama serve") from err
        except requests.RequestException as err:
            raise VisionError(f"o Ollama não respondeu: {err}") from err
        if response.status_code == 404:
            raise ToolMissingError(f"Modelo não encontrado. Baixe-o com: ollama pull {MODEL}")
        if not response.ok:
            raise VisionError(f"o Ollama respondeu com erro {response.status_code}: {response.text[:200]}")
        try:
            answer = json.loads(response.json()["message"]["content"])
        except (ValueError, KeyError, TypeError) as err:
            raise VisionError("resposta fora do formato") from err
        if not isinstance(answer, dict):
            raise VisionError("resposta fora do formato")
        return answer
