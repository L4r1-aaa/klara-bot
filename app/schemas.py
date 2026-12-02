from datetime import datetime
from enum import Enum
from typing import Optional

from pydantic import BaseModel, Field


class Categoria(str, Enum):
    duvida = "duvida"
    denuncia = "denuncia"
    spam = "spam"
    off_topic = "off_topic"
    agenda = "agenda"


class Gravidade(str, Enum):
    baixa = "baixa"
    media = "media"
    alta = "alta"


class Acao(str, Enum):
    responder = "responder"
    alertar_moderacao = "alertar_moderacao"
    apagar = "apagar"
    criar_evento = "criar_evento"


# Regra de negócio: a ação sempre é derivada da categoria.
# Assim, mesmo que a IA erre a ação, a API corrige antes de devolver.
ACAO_POR_CATEGORIA = {
    Categoria.duvida: Acao.responder,
    Categoria.off_topic: Acao.responder,
    Categoria.denuncia: Acao.alertar_moderacao,
    Categoria.spam: Acao.apagar,
    Categoria.agenda: Acao.criar_evento,
}


class Evento(BaseModel):
    titulo: str = Field(min_length=1, max_length=200)
    inicio: datetime
    fim: Optional[datetime] = None
    descricao: str = Field(default="", max_length=1000)


class MensagemEntrada(BaseModel):
    mensagem: str = Field(min_length=1, max_length=2000)
    autor: str = Field(default="desconhecido", max_length=100)
    # Só quem o bot reconhece como dono(a) da agenda pode criar eventos.
    pode_agendar: bool = False


class AnaliseSaida(BaseModel):
    categoria: Categoria
    gravidade: Gravidade
    acao: Acao
    resumo: str = Field(max_length=300)
    resposta_klara: str = Field(max_length=1500)
    evento: Optional[Evento] = None
