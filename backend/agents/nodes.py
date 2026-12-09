import logging
import re
import unicodedata

import ollama

from backend import alertas, database
from backend.schemas import CANAL_PADRAO, LOJA_PADRAO, TEMAS, Analise, Aspecto, nome_tema

from .state import FeedbackState

logger = logging.getLogger(__name__)

MODELO = "llama3.2:3b"
MAX_ASPECTOS = 5

# O prompt agora vai como mensagem "system" (as regras) e o comentário vai na mensagem
# "user". Assim o JSON dos exemplos não conflita com chaves de formatação do Python.
PROMPT_SISTEMA = """Você analisa comentários de clientes de lojas, em português, e responde com um JSON.

Campos do JSON (nesta ordem):
- aspectos: lista dos pontos citados no comentário. Cada ponto tem "tema" (um de: __TEMAS__) e o "sentimento" daquele ponto. Inclua SOMENTE temas que o texto realmente menciona (a maioria dos comentários tem 1 ou 2); nunca invente temas.
  Significado dos temas: atendimento = trato e ajuda dos funcionários; entrega = prazo, frete e chegada do pedido; preco = valor e cobrança; qualidade = o produto ou a comida em si (inclui defeito, quebrado, passar mal); ambiente = limpeza, espaço e barulho do local; tempo_espera = fila e demora no local; outro = nada disso.
- sentimento: o sentimento GERAL (positivo, negativo ou neutro). Se houver elogio e reclamação juntos, o geral é neutro.
- urgencia: "alta" se houver risco à saúde ou segurança (passar mal, intoxicação), golpe, cobrança indevida, ameaça de processo, Procon ou Reclame Aqui; "media" se houver um problema real que precisa de resposta; "baixa" para elogios e comentários sem problema.
- emocao: uma de alegria, satisfacao, neutra, decepcao, frustracao, raiva.

Exemplos:

Comentário: Adorei o atendimento, foi muito rápido!
Resposta: {"aspectos":[{"tema":"atendimento","sentimento":"positivo"},{"tema":"tempo_espera","sentimento":"positivo"}],"sentimento":"positivo","urgencia":"baixa","emocao":"alegria"}

Comentário: O produto é ótimo, mas a entrega atrasou uma semana.
Resposta: {"aspectos":[{"tema":"qualidade","sentimento":"positivo"},{"tema":"entrega","sentimento":"negativo"}],"sentimento":"neutro","urgencia":"media","emocao":"decepcao"}

Comentário: O produto chegou quebrado e ninguém me ajuda. Vou no Procon.
Resposta: {"aspectos":[{"tema":"qualidade","sentimento":"negativo"},{"tema":"atendimento","sentimento":"negativo"}],"sentimento":"negativo","urgencia":"alta","emocao":"raiva"}

Comentário: Não vale o preço, me arrependi da compra.
Resposta: {"aspectos":[{"tema":"preco","sentimento":"negativo"}],"sentimento":"negativo","urgencia":"media","emocao":"decepcao"}

Comentário: Comi lá ontem e tive intoxicação. O gerente nem pediu desculpas.
Resposta: {"aspectos":[{"tema":"qualidade","sentimento":"negativo"},{"tema":"atendimento","sentimento":"negativo"}],"sentimento":"negativo","urgencia":"alta","emocao":"raiva"}

Comentário: Esperava muito mais dessa loja, fiquei decepcionado.
Resposta: {"aspectos":[{"tema":"outro","sentimento":"negativo"}],"sentimento":"negativo","urgencia":"baixa","emocao":"decepcao"}

Comentário: Comprei na terça e chegou na sexta.
Resposta: {"aspectos":[{"tema":"entrega","sentimento":"neutro"}],"sentimento":"neutro","urgencia":"baixa","emocao":"neutra"}
""".replace("__TEMAS__", ", ".join(TEMAS))


# ---------------------------------------------------------------------------
# Plano B: regras simples, usadas quando o modelo falha
# ---------------------------------------------------------------------------
# Propositalmente simples: é uma rede de segurança, não um classificador de verdade.
# Os "radicais" são o começo das palavras (sem acento): "atras" pega atraso, atrasou...
RADICAIS_NEGATIVOS = (
    "pessim", "horrivel", "terrivel", "ruim", "lent", "demor", "atras", "quebrad",
    "defeito", "arrepend", "decepcion", "golpe", "fraude", "descaso", "bug",
    "nao_recomend", "nao_gostei", "nao_vale", "nao_funciona", "nunca_mais",
)
RADICAIS_POSITIVOS = (
    "adorei", "amei", "gostei", "otimo", "excelente", "perfeito", "maravilh",
    "incrivel", "recomendo", "rapid", "satisfeit", "parabens", "atencios",
)
RADICAIS_TEMAS = {
    "atendimento": ("atendi", "atendente", "vendedor", "gerente", "funcionario", "equipe", "grosseir"),
    "entrega": ("entrega", "entreg", "chegou", "frete", "correio", "transportadora", "atras"),
    "preco": ("preco", "caro", "barato", "valor", "pagu", "cobranc", "desconto"),
    "qualidade": ("qualidade", "produto", "quebrad", "defeito", "funciona", "material"),
    "ambiente": ("ambiente", "limpo", "limpeza", "sujo", "barulho", "banheiro"),
    "tempo_espera": ("espera", "demora", "fila", "lento", "esperei"),
}
# Rede de segurança: se uma dessas frases aparece, a urgência vira "alta" mesmo que o modelo erre.
# Frases específicas de propósito ("processo" sozinho daria muito alarme falso).
FRASES_URGENTES = (
    "procon", "reclame aqui", "vou processar", "justica", "advogad", "golpe", "fraude",
    "intoxic", "passei mal", "cobranca indevida", "cobrado duas vezes", "cobrou duas vezes",
    "policia", "denunci",
)


def _normalizar(texto: str) -> str:
    """Minúsculas e sem acentos: 'Péssimo' -> 'pessimo'."""
    decomposto = unicodedata.normalize("NFD", texto.lower())
    return "".join(c for c in decomposto if unicodedata.category(c) != "Mn")


def _contar(radicais: tuple, tokens: list[str]) -> int:
    return sum(any(t.startswith(r) for t in tokens) for r in radicais)


def _tem_frase_urgente(texto: str) -> bool:
    normal = _normalizar(texto)
    return any(frase in normal for frase in FRASES_URGENTES)


def classify_by_rules(texto: str) -> Analise:
    normal = _normalizar(texto)
    # Cola a negação na palavra seguinte: "não recomendo" -> "nao_recomendo"
    normal = re.sub(r"\b(nao|nunca)\s+(\w+)", r"\1_\2", normal)
    tokens = re.findall(r"\w+", normal)

    negativos = _contar(RADICAIS_NEGATIVOS, tokens)
    positivos = _contar(RADICAIS_POSITIVOS, tokens)
    if positivos > negativos:
        sentimento = "positivo"
    elif negativos > positivos:
        sentimento = "negativo"
    else:
        sentimento = "neutro"

    # As regras não sabem o sentimento de cada tema: usam o geral para todos.
    temas = [tema for tema, radicais in RADICAIS_TEMAS.items() if _contar(radicais, tokens)]
    aspectos = [Aspecto(tema=t, sentimento=sentimento) for t in temas] or [
        Aspecto(tema="outro", sentimento=sentimento)
    ]

    if any(frase in normal for frase in FRASES_URGENTES):
        urgencia = "alta"
    elif sentimento == "negativo":
        urgencia = "media"
    else:
        urgencia = "baixa"

    if urgencia == "alta":
        emocao = "raiva"
    else:
        emocao = {"negativo": "frustracao", "positivo": "satisfacao", "neutro": "neutra"}[sentimento]

    return Analise(aspectos=aspectos, sentimento=sentimento, urgencia=urgencia, emocao=emocao)


# ---------------------------------------------------------------------------
# Chamada ao modelo
# ---------------------------------------------------------------------------
def _analisar_com_llm(texto: str) -> Analise:
    resposta = ollama.chat(
        model=MODELO,
        messages=[
            {"role": "system", "content": PROMPT_SISTEMA},
            {"role": "user", "content": f"Comentário: {texto}\nResposta:"},
        ],
        # format = o schema do Pydantic. O Ollama só gera JSON que obedeça a ele.
        format=Analise.model_json_schema(),
        options={"temperature": 0},
    )
    # Valida de novo do nosso lado: se algo vier fora do combinado, levanta erro
    return Analise.model_validate_json(resposta["message"]["content"])


def _limpar_aspectos(analise: Analise) -> list[dict]:
    """Tira temas repetidos, limita a quantidade e garante pelo menos um aspecto."""
    vistos, aspectos = set(), []
    for aspecto in analise.aspectos:
        if aspecto.tema not in vistos:
            vistos.add(aspecto.tema)
            aspectos.append(aspecto.model_dump())
    aspectos = aspectos[:MAX_ASPECTOS]
    return aspectos or [{"tema": "outro", "sentimento": analise.sentimento}]


# ---------------------------------------------------------------------------
# Nodes do grafo
# ---------------------------------------------------------------------------
def clean_text(state: FeedbackState) -> dict:
    texto = " ".join(state["comment"].split())  # remove espaços e quebras extras
    return {"cleaned_comment": texto}


def analyze_feedback(state: FeedbackState) -> dict:
    texto = state["cleaned_comment"]
    try:
        analise = _analisar_com_llm(texto)
        fonte = "llm"
    except Exception as erro:  # modelo fora do ar, JSON inválido, valor fora da lista...
        logger.warning("Falha na análise com o modelo (%s). Usando as regras.", erro)
        analise = classify_by_rules(texto)
        fonte = "regras"

    urgencia, origem = analise.urgencia, "modelo"
    if fonte == "regras":
        origem = "palavra-chave"
    elif urgencia != "alta" and analise.sentimento != "positivo" and _tem_frase_urgente(texto):
        urgencia, origem = "alta", "palavra-chave"  # o modelo subestimou: as palavras-chave corrigem

    return {
        "sentiment": analise.sentimento,
        "aspects": _limpar_aspectos(analise),
        "urgency": urgencia,
        "urgency_source": origem,
        "emotion": analise.emocao,
        "analysis_source": fonte,
    }


def route_after_analysis(state: FeedbackState) -> str:
    # Só devolve uma "chave"; quem decide o destino é o mapeamento no grafo.
    if state["sentiment"] == "negativo" or state["urgency"] == "alta":
        return "revisar"
    return "seguir"


def flag_for_review(state: FeedbackState) -> dict:
    return {"needs_review": True}


def build_summary(state: FeedbackState) -> dict:
    temas = ", ".join(nome_tema(a["tema"]) for a in state["aspects"])
    return {
        "summary": (
            f"Comentário {state['sentiment']} sobre {temas} "
            f"(urgência {state['urgency']}): {state['cleaned_comment']}"
        ),
        "needs_review": state.get("needs_review", False),
    }


def save_to_db(state: FeedbackState) -> dict:
    feedback_id = database.salvar_feedback(
        loja=state.get("store") or LOJA_PADRAO,
        canal=state.get("channel") or CANAL_PADRAO,
        comentario=state["cleaned_comment"],
        sentimento=state["sentiment"],
        urgencia=state["urgency"],
        emocao=state["emotion"],
        resumo=state["summary"],
        precisa_revisao=state["needs_review"],
        fonte_analise=state["analysis_source"],
        aspectos=state["aspects"],
        criado_em=state.get("created_at"),
    )
    return {"feedback_id": feedback_id}


def route_after_save(state: FeedbackState) -> str:
    # Importação de histórico (tem created_at) não dispara alerta: seriam dezenas de mensagens antigas.
    if state["urgency"] == "alta" and not state.get("created_at"):
        return "alertar"
    return "fim"


def send_alert(state: FeedbackState) -> dict:
    texto = (
        f"ALERTA - urgência alta ({state.get('store') or LOJA_PADRAO})\n"
        f"Canal: {state.get('channel') or CANAL_PADRAO} | detectado por: {state['urgency_source']}\n\n"
        f"{state['cleaned_comment'][:400]}"
    )
    enviado = alertas.enviar_telegram(texto)  # False se o Telegram não estiver configurado
    database.registrar_alerta(state["feedback_id"], state["urgency_source"], enviado)
    return {"alert_sent": enviado}