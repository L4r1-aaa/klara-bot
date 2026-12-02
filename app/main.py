from datetime import timedelta

from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException
from pydantic import ValidationError

load_dotenv(override=True)

from . import ia  # noqa: E402
from .schemas import (  # noqa: E402
    ACAO_POR_CATEGORIA,
    Acao,
    AnaliseSaida,
    Categoria,
    MensagemEntrada,
)
from .tempo import agora, fuso  # noqa: E402

app = FastAPI(
    title="Klara - Triagem de mensagens e agenda",
    description="Classifica mensagens de uma comunidade, gera a resposta da Klara "
    "e interpreta pedidos de agenda.",
    version="1.1.0",
)


@app.get("/saude")
async def saude():
    return {"status": "ok"}


def _recusar(analise: AnaliseSaida, texto: str) -> None:
    analise.acao = Acao.responder
    analise.evento = None
    analise.resposta_klara = texto


def _tratar_agenda(analise: AnaliseSaida, pode_agendar: bool, agora_) -> None:
    """Valida o pedido de agenda antes de deixar o n8n criar o evento."""
    if not pode_agendar:
        _recusar(
            analise,
            "Desculpe, só a pessoa responsável pela agenda pode me pedir para anotar compromissos.",
        )
        return

    ev = analise.evento
    if ev is None:
        # A IA não encontrou data/hora: a resposta dela já pede o que falta.
        analise.acao = Acao.responder
        if not analise.resposta_klara:
            analise.resposta_klara = "Pode me dizer o dia e a hora do compromisso?"
        return

    tz = fuso()
    if ev.inicio.tzinfo is None:
        ev.inicio = ev.inicio.replace(tzinfo=tz)
    if ev.fim is not None and ev.fim.tzinfo is None:
        ev.fim = ev.fim.replace(tzinfo=tz)
    if ev.fim is None or ev.fim <= ev.inicio:
        ev.fim = ev.inicio + timedelta(hours=1)

    if ev.inicio < agora_ - timedelta(minutes=5):
        _recusar(analise, "Esse horário já passou. Quer escolher outro dia ou hora?")


@app.post("/analisar", response_model=AnaliseSaida)
async def analisar(entrada: MensagemEntrada):
    momento = agora()
    try:
        bruto = await ia.classificar(entrada.mensagem, entrada.autor, momento)
        analise = AnaliseSaida.model_validate(bruto)
    except ia.ErroIA as e:
        raise HTTPException(status_code=502, detail=str(e))
    except ValidationError as e:
        raise HTTPException(
            status_code=502,
            detail=f"A IA devolveu um JSON fora do formato esperado: {e.errors()}",
        )

    # Validação extra: a ação é sempre coerente com a categoria.
    analise.acao = ACAO_POR_CATEGORIA[analise.categoria]

    if analise.categoria == Categoria.spam:
        analise.resposta_klara = ""  # spam não recebe resposta pública
    if analise.categoria == Categoria.agenda:
        _tratar_agenda(analise, entrada.pode_agendar, momento)
    else:
        analise.evento = None
    return analise
