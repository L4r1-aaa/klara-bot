from datetime import datetime

from fastapi.testclient import TestClient

from app import ia, main
from app.main import app
from app.tempo import fuso

client = TestClient(app)

# "Agora" fixo nos testes: sábado, 28/11/2026, 10h
AGORA = datetime(2026, 11, 28, 10, 0, tzinfo=fuso())


def _fake(retorno):
    async def _f(*args, **kwargs):
        return retorno

    return _f


def _agenda(evento):
    return {
        "categoria": "agenda", "gravidade": "baixa", "acao": "criar_evento",
        "resumo": "Pede para marcar algo.", "resposta_klara": "Anotado!",
        "evento": evento,
    }


def _usar(monkeypatch, retorno):
    monkeypatch.setattr(ia, "classificar", _fake(retorno))
    monkeypatch.setattr(main, "agora", lambda: AGORA)


def test_saude():
    assert client.get("/saude").json() == {"status": "ok"}


def test_duvida(monkeypatch):
    _usar(monkeypatch, {
        "categoria": "duvida", "gravidade": "baixa", "acao": "responder",
        "resumo": "Pergunta o horário.", "resposta_klara": "Vou verificar!",
    })
    r = client.post("/analisar", json={"mensagem": "Que horas é o evento?"})
    assert r.status_code == 200
    assert r.json()["acao"] == "responder"
    assert r.json()["evento"] is None


def test_acao_corrigida_pela_categoria(monkeypatch):
    # IA erra a ação: a API corrige com base na categoria.
    _usar(monkeypatch, {
        "categoria": "spam", "gravidade": "baixa", "acao": "responder",
        "resumo": "Propaganda.", "resposta_klara": "oi",
    })
    r = client.post("/analisar", json={"mensagem": "COMPRE AGORA"})
    assert r.json()["acao"] == "apagar"
    assert r.json()["resposta_klara"] == ""


def test_json_invalido_da_ia(monkeypatch):
    _usar(monkeypatch, {"categoria": "inventada"})
    r = client.post("/analisar", json={"mensagem": "oi"})
    assert r.status_code == 502


def test_mensagem_vazia():
    r = client.post("/analisar", json={"mensagem": ""})
    assert r.status_code == 422


def test_agenda_autorizada_cria_evento(monkeypatch):
    _usar(monkeypatch, _agenda({
        "titulo": "Reunião do grupo", "inicio": "2026-11-30T14:00:00-03:00",
    }))
    r = client.post("/analisar", json={"mensagem": "marca reunião segunda 14h", "pode_agendar": True})
    corpo = r.json()
    assert corpo["acao"] == "criar_evento"
    assert corpo["evento"]["titulo"] == "Reunião do grupo"
    assert corpo["evento"]["fim"].startswith("2026-11-30T15:00:00")  # +1h por padrão


def test_agenda_sem_permissao(monkeypatch):
    _usar(monkeypatch, _agenda({
        "titulo": "Reunião", "inicio": "2026-11-30T14:00:00-03:00",
    }))
    r = client.post("/analisar", json={"mensagem": "marca reunião segunda 14h"})
    corpo = r.json()
    assert corpo["acao"] == "responder"
    assert corpo["evento"] is None


def test_agenda_sem_hora_pede_informacao(monkeypatch):
    retorno = _agenda(None)
    retorno["resposta_klara"] = "Em que horário?"
    _usar(monkeypatch, retorno)
    r = client.post("/analisar", json={"mensagem": "me lembra sexta", "pode_agendar": True})
    corpo = r.json()
    assert corpo["acao"] == "responder"
    assert corpo["resposta_klara"] == "Em que horário?"


def test_agenda_no_passado(monkeypatch):
    _usar(monkeypatch, _agenda({
        "titulo": "Dentista", "inicio": "2026-11-27T15:00:00-03:00",
    }))
    r = client.post("/analisar", json={"mensagem": "marca dentista ontem 15h", "pode_agendar": True})
    corpo = r.json()
    assert corpo["acao"] == "responder"
    assert corpo["evento"] is None


def test_evento_ignorado_fora_da_agenda(monkeypatch):
    _usar(monkeypatch, {
        "categoria": "duvida", "gravidade": "baixa", "acao": "responder",
        "resumo": "x", "resposta_klara": "y",
        "evento": {"titulo": "Intruso", "inicio": "2026-11-30T14:00:00-03:00"},
    })
    r = client.post("/analisar", json={"mensagem": "oi", "pode_agendar": True})
    assert r.json()["evento"] is None
