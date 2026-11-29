import re
from .state import FeedbackState

POSITIVAS = {"ótimo", "excelente", "adorei", "bom", "gostei", "perfeito"}
NEGATIVAS = {"ruim", "péssimo", "horrível", "odiei", "lento", "erro", "bug"}

def clean_text(state: FeedbackState) -> dict:
    texto = " ".join(state["comment"].split())  # remove espaços e quebras extras
    return {"cleaned_comment": texto}

def classify_sentiment(state: FeedbackState) -> dict:
    palavras = set(re.findall(r"\w+", state["cleaned_comment"].lower()))
    pos = len(palavras & POSITIVAS)
    neg = len(palavras & NEGATIVAS)

    if pos > neg:
        sentimento = "positivo"
    elif neg > pos:
        sentimento = "negativo"
    else:
        sentimento = "neutro"
    return {"sentiment": sentimento}

def build_summary(state: FeedbackState) -> dict:
    return {
        "summary": f"Comentário {state['sentiment']}: {state['cleaned_comment']}",
        "needs_review": state.get("needs_review", False),
    }

def route_after_sentiment(state: FeedbackState) -> str:
    # Só devolve uma "chave"; quem decide o destino é o mapeamento no grafo
    return "negativo" if state["sentiment"] == "negativo" else "outro"

def flag_for_review(state: FeedbackState) -> dict:
    return {"needs_review": True}