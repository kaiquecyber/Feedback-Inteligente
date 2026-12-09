"""Mede a qualidade da análise do modelo contra um gabarito (nada é gravado no banco).

Uso (na raiz do projeto):
    python avaliar_modelo.py
    python avaliar_modelo.py --modelo llama3.1:8b
"""
import argparse
import os
import time

os.environ.setdefault("FEEDBACK_DB", "teste.db")  # só por precaução

from backend.agents import nodes

# (comentário, sentimento, urgência, {temas})
# Gabarito = julgamento humano: revise e ajuste ao seu gosto. Regras usadas: comentário
# misto (elogio + reclamação) = neutro/media; urgência alta = saúde, golpe, cobrança
# indevida ou ameaça de processo.
GABARITO = [
    ("A vendedora foi super atenciosa e me ajudou a escolher.", "positivo", "baixa", {"atendimento"}),
    ("Chegou dois dias antes do prazo, parabéns!", "positivo", "baixa", {"entrega"}),
    ("Passei mal depois de comer aí e ninguém me atendeu. Vou ao Procon.", "negativo", "alta", {"atendimento", "qualidade"}),
    ("Esperei 40 minutos na fila e só tinha um caixa aberto.", "negativo", "media", {"tempo_espera"}),
    ("Preço muito acima do mercado, achei abusivo.", "negativo", "media", {"preco"}),
    ("A loja estava suja e o banheiro sem papel.", "negativo", "media", {"ambiente"}),
    ("Fui cobrado duas vezes no cartão e ninguém resolve.", "negativo", "alta", {"preco", "atendimento"}),
    ("O sanduíche estava ótimo, mas demoraram 50 minutos para entregar.", "neutro", "media", {"qualidade", "tempo_espera"}),
    ("Ambiente agradável e limpo, voltarei com certeza.", "positivo", "baixa", {"ambiente"}),
    ("Fui até a loja na quarta-feira de manhã.", "neutro", "baixa", {"outro"}),
    ("Produto veio com defeito e a loja se recusa a trocar. Vou entrar na Justiça.", "negativo", "alta", {"qualidade", "atendimento"}),
    ("Péssimo, nunca mais compro aqui.", "negativo", "media", {"outro"}),
    ("O aplicativo travou na hora de finalizar a compra.", "negativo", "media", {"outro"}),
    ("Atendimento nota 10, mas o preço é salgado.", "neutro", "media", {"atendimento", "preco"}),
    ("A entrega atrasou três dias.", "negativo", "media", {"entrega"}),
    ("Preço justo e produto de ótima qualidade.", "positivo", "baixa", {"preco", "qualidade"}),
    ("Encontrei um fio de cabelo no prato e o garçom foi grosseiro quando reclamei.", "negativo", "media", {"qualidade", "atendimento"}),
    ("Achei um golpe: o site me cobrou e o produto nunca chegou.", "negativo", "alta", {"entrega", "preco"}),
    # --- adicionados na Etapa 3: comentários curtos/ambíguos e mais casos graves ---
    ("Esperava mais.", "negativo", "baixa", {"outro"}),
    ("Esperava mais, não recomendo.", "negativo", "baixa", {"outro"}),
    ("Meu filho passou mal depois do lanche que comprei aí.", "negativo", "alta", {"qualidade"}),
    ("Vou registrar no Reclame Aqui, ninguém me responde.", "negativo", "alta", {"atendimento"}),
    ("Cobraram um valor que eu não autorizei no meu cartão.", "negativo", "alta", {"preco"}),
    ("Foi fraude: paguei e não recebi nada.", "negativo", "alta", {"entrega", "preco"}),
    ("Atendente ótima, mas a fila estava enorme.", "neutro", "media", {"atendimento", "tempo_espera"}),
]


def main() -> None:
    parser = argparse.ArgumentParser(description="Avalia o modelo contra o gabarito.")
    parser.add_argument("--modelo", default=nodes.MODELO)
    nodes.MODELO = parser.parse_args().modelo

    try:  # aquecimento: o primeiro uso carrega o modelo na memória e distorceria o tempo
        nodes._analisar_com_llm("Tudo certo.")
    except Exception:
        pass

    acerto_sent = acerto_urg = identicos = falhas = 0
    alta_total = alta_ok = 0
    vp = fp = fn = 0  # temas: acertos, sobras, faltas
    segundos = 0.0
    divergencias = []

    for texto, sent, urg, temas in GABARITO:
        alta_total += urg == "alta"
        inicio = time.perf_counter()
        try:
            analise = nodes._analisar_com_llm(texto)
        except Exception as erro:
            falhas += 1
            fn += len(temas)
            divergencias.append(f"FALHOU ({erro.__class__.__name__}): {texto}")
            continue
        segundos += time.perf_counter() - inicio

        previstos = {a.tema for a in analise.aspectos}
        acerto_sent += analise.sentimento == sent
        acerto_urg += analise.urgencia == urg
        alta_ok += urg == "alta" and analise.urgencia == "alta"
        identicos += previstos == temas
        vp += len(previstos & temas)
        fp += len(previstos - temas)
        fn += len(temas - previstos)

        if (analise.sentimento, analise.urgencia, previstos) != (sent, urg, temas):
            divergencias.append(
                f"{texto}\n     esperado: {sent}/{urg}/{sorted(temas)}"
                f"\n     veio    : {analise.sentimento}/{analise.urgencia}/{sorted(previstos)}"
            )

    n = len(GABARITO)
    respondidos = max(n - falhas, 1)
    precisao = vp / (vp + fp) if vp + fp else 0
    recall = vp / (vp + fn) if vp + fn else 0
    print(f"\nModelo: {nodes.MODELO} | {n} comentários | {segundos / respondidos:.1f}s por comentário | falhas: {falhas}")
    print(f"Sentimento correto : {acerto_sent}/{n}")
    print(f"Urgência correta   : {acerto_urg}/{n}")
    print(f"Urgência ALTA pega : {alta_ok}/{alta_total}   <- o erro mais caro")
    print(f"Temas              : precisão {precisao:.0%} | recall {recall:.0%} | identicos ao gabarito em {identicos}/{n}")
    if divergencias:
        print("\nDivergências:")
        for d in divergencias:
            print(" -", d)


if __name__ == "__main__":
    main()