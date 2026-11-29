import ollama

MODELO = "gpt-oss:20b-cloud"

# Registra o modelo na nuvem no seu Ollama local (é leve, não baixa o modelo inteiro)
ollama.pull(MODELO)

resposta = ollama.chat(
    model=MODELO,
    messages=[{
        "role": "user",
        "content": "Responda com UMA palavra: positivo, negativo ou neutro. "
                   "Comentário: Esperava mais, não recomendo.",
    }],
)
print(resposta["message"]["content"])