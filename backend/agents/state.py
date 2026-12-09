from typing import TypedDict, Literal


class FeedbackState(TypedDict, total=False):
    # total=False torna todos os campos opcionais. Isso é necessário porque, no início,
    # só os campos de ENTRADA existem. Os outros nascem conforme os nodes rodam.

    # --- Entrada (vem da API ou da importação de CSV) ---
    comment: str
    store: str       # nome da loja
    channel: str     # de onde veio: formulario, google, instagram, whatsapp...
    created_at: str  # opcional: data do feedback (usada ao importar CSV antigo)

    # --- Preenchido pelos nodes ---
    cleaned_comment: str
    sentiment: Literal["positivo", "negativo", "neutro"]
    aspects: list[dict]  # [{"tema": "entrega", "sentimento": "negativo"}, ...]
    urgency: Literal["baixa", "media", "alta"]
    emotion: str
    urgency_source: str  # quem apontou a urgência: "modelo" ou "palavra-chave"
    analysis_source: Literal["llm", "regras"]  # quem fez a análise: o modelo ou o plano B
    summary: str
    needs_review: bool
    feedback_id: int  # id da linha salva no banco
    alert_sent: bool  # True se o alerta chegou no Telegram