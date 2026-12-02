import json
import os
from datetime import datetime

import httpx

from .prompt import SYSTEM_PROMPT
from .tempo import descrever

GEMINI_URL = "https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"


class ErroIA(Exception):
    """Falha ao falar com a IA ou ao interpretar a resposta dela."""


def _limpar_json(texto: str) -> str:
    """Remove cercas de markdown caso o modelo devolva ```json ... ```."""
    texto = texto.strip()
    if texto.startswith("```"):
        texto = texto.strip("`")
        if texto.lower().startswith("json"):
            texto = texto[4:]
    return texto.strip()


async def classificar(mensagem: str, autor: str, agora: datetime) -> dict:
    api_key = os.getenv("GEMINI_API_KEY")
    if not api_key:
        raise ErroIA("GEMINI_API_KEY não configurada.")

    model = os.getenv("GEMINI_MODEL", "gemini-3.6-flash")
    texto_usuario = (
        f"Data e hora atuais: {descrever(agora)}\n"
        f"Autor: {autor}\n"
        f"Mensagem: {mensagem}"
    )
    payload = {
        "systemInstruction": {"parts": [{"text": SYSTEM_PROMPT}]},
        "contents": [{"role": "user", "parts": [{"text": texto_usuario}]}],
        "generationConfig": {
            "temperature": 0.4,
            "responseMimeType": "application/json",
        },
    }

    try:
        async with httpx.AsyncClient(timeout=90) as client:
            resp = await client.post(
                GEMINI_URL.format(model=model),
                json=payload,
                headers={"x-goog-api-key": api_key},
            )
            resp.raise_for_status()
        texto = resp.json()["candidates"][0]["content"]["parts"][0]["text"]
        return json.loads(_limpar_json(texto))
    except httpx.HTTPError as e:
        raise ErroIA(f"Erro ao chamar o Gemini: {type(e).__name__}: {e}") from e
    except (KeyError, IndexError, json.JSONDecodeError) as e:
        raise ErroIA(f"Resposta da IA em formato inesperado: {e}") from e
