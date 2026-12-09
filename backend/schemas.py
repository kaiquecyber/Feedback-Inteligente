from typing import Literal, get_args

from pydantic import BaseModel, ConfigDict, Field

LOJA_PADRAO = "Loja Padrão"
CANAL_PADRAO = "formulario"

# Os valores permitidos ficam aqui, num lugar só. O modelo é OBRIGADO a escolher entre eles.
Sentimento = Literal["positivo", "negativo", "neutro"]
Urgencia = Literal["baixa", "media", "alta"]
Emocao = Literal["alegria", "satisfacao", "neutra", "decepcao", "frustracao", "raiva"]
Tema = Literal[
    "atendimento", "entrega", "preco", "qualidade", "ambiente", "tempo_espera", "outro"
]

TEMAS = get_args(Tema)  # ("atendimento", "entrega", ...) -> usado no prompt

NOMES_TEMAS = {"preco": "preço", "tempo_espera": "tempo de espera"}


def nome_tema(tema: str) -> str:
    """Nome para mostrar ao usuário: 'tempo_espera' -> 'tempo de espera'."""
    return NOMES_TEMAS.get(tema, tema)


# ---------------------------------------------------------------------------
# 1) O que o MODELO (LLM) devolve
# ---------------------------------------------------------------------------
class Aspecto(BaseModel):
    tema: Tema
    sentimento: Sentimento


class Analise(BaseModel):
    # A ordem importa: o modelo gera campo por campo, então os aspectos vêm primeiro
    # e o sentimento geral depois, já "sabendo" o que foi dito sobre cada ponto.
    aspectos: list[Aspecto]
    sentimento: Sentimento  # sentimento GERAL do comentário
    urgencia: Urgencia
    emocao: Emocao


# ---------------------------------------------------------------------------
# 2) O que a API recebe e devolve
# ---------------------------------------------------------------------------
class FeedbackRequest(BaseModel):
    # str_strip_whitespace tira espaços do começo e do fim antes de validar o tamanho
    model_config = ConfigDict(str_strip_whitespace=True)

    comentario: str = Field(min_length=2, max_length=2000)
    loja: str = Field(default=LOJA_PADRAO, min_length=1, max_length=80)
    canal: str = Field(default=CANAL_PADRAO, min_length=1, max_length=40)


class FeedbackResponse(BaseModel):
    # Campos que já existiam (o front atual depende deles)
    message: str
    comentario_recebido: str
    quantidade_caracteres: int
    sentimento: str
    resumo: str
    precisa_revisao: bool
    # Campos novos
    id: int
    loja: str
    canal: str
    aspectos: list[Aspecto]
    urgencia: str
    emocao: str
    fonte_analise: str  # "llm" ou "regras"


class FeedbackItem(BaseModel):
    """Um feedback já salvo, como aparece na listagem."""

    id: int
    loja: str
    canal: str
    comentario: str
    sentimento: str
    urgencia: str
    emocao: str
    resumo: str
    precisa_revisao: bool
    fonte_analise: str
    criado_em: str
    aspectos: list[Aspecto]
    alertado: bool = False  # True se gerou um alerta de urgência alta


class LoteResponse(BaseModel):
    message: str
    total_linhas: int
    importados: int
    ignorados: int
    erros: list[str]