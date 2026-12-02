import os
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

DIAS = ["segunda-feira", "terça-feira", "quarta-feira", "quinta-feira",
        "sexta-feira", "sábado", "domingo"]


def fuso():
    """Fuso configurado em TIMEZONE (padrão America/Sao_Paulo)."""
    nome = os.getenv("TIMEZONE", "America/Sao_Paulo")
    try:
        return ZoneInfo(nome)
    except ZoneInfoNotFoundError:
        # Plano B (Brasil não tem horário de verão desde 2019)
        return timezone(timedelta(hours=-3))


def agora() -> datetime:
    return datetime.now(fuso())


def descrever(momento: datetime) -> str:
    return f"{momento.isoformat(timespec='minutes')} ({DIAS[momento.weekday()]})"
