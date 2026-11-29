import re
import ollama
from .state import FeedbackState

MODELO = "llama3.2:3b"
VALIDOS = {"positivo", "negativo", "neutro"}

PROMPT = """Você classifica o sentimento de comentários de clientes em português.
Responda com UMA palavra: positivo, negativo ou neutro.

Comentário: Adorei o atendimento, foi muito rápido!
Sentimento: positivo

Comentário: O produto chegou quebrado e ninguém me ajuda.
Sentimento: negativo

Comentário: Não vale o preço, me arrependi da compra.
Sentimento: negativo

Comentário: Comprei na terça e chegou na sexta.
Sentimento: neutro

Comentário: {comentario}
Sentimento:"""

def clean_text(state: FeedbackState) -> dict:
    texto = " ".join(state["comment"].split())  # remove espaços e quebras extras
    return {"cleaned_comment": texto}

def classify_sentiment(state: FeedbackState) -> dict:
    try:
        resposta = ollama.chat(
            model=MODELO,
            messages=[{
                "role": "user",
                "content": PROMPT.format(comentario=state["cleaned_comment"]),
            }],
            options={"temperature": 0},
        )
        texto = resposta["message"]["content"].lower()
    except Exception as erro:
        print(f"Falha ao chamar o modelo: {erro}")
        return classify_by_rules(state)  # plano B: as regras antigas

    palavras = re.findall(r"\w+", texto)
    sentimento = next((p for p in palavras if p in VALIDOS), "neutro")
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