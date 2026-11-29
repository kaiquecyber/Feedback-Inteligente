import re
import ollama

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

def classificar(comentario: str) -> str:
    resposta = ollama.chat(
        model=MODELO,
        messages=[{"role": "user", "content": PROMPT.format(comentario=comentario)}],
        options={"temperature": 0},
    )
    texto = resposta["message"]["content"].lower()
    palavras = re.findall(r"\w+", texto)
    return next((p for p in palavras if p in VALIDOS), "neutro")

testes = [
    "Esperava mais, não recomendo.",
    "Adorei, excelente!",
    "Péssimo, o app está lento e cheio de bug",
    "Chegou na quinta-feira.",
]
for t in testes:
    print(f"{t!r} -> {classificar(t)}")