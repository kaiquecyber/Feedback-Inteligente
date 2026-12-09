"""Gera dados de demonstração SEM chamar o modelo: ~300 feedbacks de 3 lojas em 8 semanas.

    python gerar_demo.py             # recria os dados de demonstração
    python gerar_demo.py --remover   # só apaga os dados de demonstração

Os feedbacks de demonstração ficam marcados com fonte_analise = 'demo' e não mexem nos seus dados reais.
"""
import argparse
import random
from datetime import datetime, timedelta, timezone

from backend import database
from backend.schemas import nome_tema

LOJAS = ("Loja Centro", "Loja Norte", "Loja Sul")
CANAIS = ("google", "instagram", "whatsapp", "formulario")

# tipo: (sentimento, urgência, emoção, aspectos, [textos possíveis])
TIPOS = {
    "atend_pos": ("positivo", "baixa", "alegria", [("atendimento", "positivo")], [
        "A vendedora foi super atenciosa e me ajudou a escolher.",
        "Fui muito bem atendido, equipe educada e rápida.",
        "Atendimento nota 10, voltarei com certeza!"]),
    "atend_neg": ("negativo", "media", "frustracao", [("atendimento", "negativo")], [
        "O atendente foi grosseiro quando fiz uma pergunta.",
        "Ninguém me atendeu, acabei indo embora.",
        "Fui mal atendido e ninguém quis resolver meu problema."]),
    "entrega_pos": ("positivo", "baixa", "satisfacao", [("entrega", "positivo")], [
        "Chegou antes do prazo, parabéns!",
        "Entrega rápida e embalagem perfeita.",
        "Pedido entregue certinho, no dia combinado."]),
    "entrega_neg": ("negativo", "media", "frustracao", [("entrega", "negativo")], [
        "A entrega atrasou mais de uma semana.",
        "Pedi há dez dias e até agora nada de chegar.",
        "Entregaram no endereço errado e ninguém avisou."]),
    "preco_pos": ("positivo", "baixa", "satisfacao", [("preco", "positivo")], [
        "Preço justo e promoções muito boas.",
        "Ótimo custo-benefício, valeu cada centavo."]),
    "preco_neg": ("negativo", "media", "decepcao", [("preco", "negativo")], [
        "Preço acima do mercado, achei caro demais.",
        "Não vale o que cobram, me arrependi."]),
    "espera_pos": ("positivo", "baixa", "alegria", [("tempo_espera", "positivo")], [
        "Foi rápido, nem precisei esperar na fila.",
        "Atendimento ágil, saí em poucos minutos."]),
    "espera_neg": ("negativo", "media", "frustracao", [("tempo_espera", "negativo")], [
        "Fila enorme, esperei quase uma hora.",
        "Demoraram demais para me atender no caixa.",
        "Só tinha um caixa aberto e a espera foi interminável."]),
    "qualidade_pos": ("positivo", "baixa", "satisfacao", [("qualidade", "positivo")], [
        "Produto excelente, superou minhas expectativas.",
        "Ótima qualidade, recomendo!",
        "Material muito bom e bem acabado."]),
    "qualidade_neg": ("negativo", "media", "decepcao", [("qualidade", "negativo")], [
        "O produto veio com defeito.",
        "A qualidade deixou a desejar, quebrou em uma semana."]),
    "ambiente_pos": ("positivo", "baixa", "satisfacao", [("ambiente", "positivo")], [
        "Loja limpa e organizada, ambiente agradável.",
        "Espaço confortável e bem cuidado."]),
    "ambiente_neg": ("negativo", "media", "frustracao", [("ambiente", "negativo")], [
        "A loja estava suja e muito barulhenta.",
        "O banheiro estava sem condições de uso."]),
    "misto_entrega": ("neutro", "media", "decepcao", [("qualidade", "positivo"), ("entrega", "negativo")], [
        "O produto é ótimo, mas a entrega atrasou.",
        "Gostei da qualidade, só a entrega foi bem lenta."]),
    "misto_fila": ("neutro", "media", "decepcao", [("atendimento", "positivo"), ("tempo_espera", "negativo")], [
        "Atendente ótima, mas a fila estava enorme."]),
    "neutro": ("neutro", "baixa", "neutra", [("outro", "neutro")], [
        "Fui à loja na quarta-feira de manhã.",
        "Retirei meu pedido no balcão.",
        "Comprei na terça e chegou na sexta."]),
    "grave_saude": ("negativo", "alta", "raiva", [("qualidade", "negativo"), ("atendimento", "negativo")], [
        "Passei mal depois de comer aí e ninguém me atendeu. Vou ao Procon.",
        "Meu filho teve intoxicação depois do lanche daqui."]),
    "grave_cobranca": ("negativo", "alta", "raiva", [("preco", "negativo"), ("atendimento", "negativo")], [
        "Fui cobrado duas vezes no cartão e ninguém resolve.",
        "Cobraram um valor que eu não autorizei. Vou ao Reclame Aqui."]),
    "grave_golpe": ("negativo", "alta", "raiva", [("entrega", "negativo"), ("preco", "negativo")], [
        "Paguei e o produto nunca chegou. Isso é golpe!",
        "Foi fraude: paguei e não recebi nada."]),
}

BASE = {
    "atend_pos": 14, "atend_neg": 3, "entrega_pos": 8, "entrega_neg": 3, "preco_pos": 5,
    "preco_neg": 3, "espera_pos": 4, "espera_neg": 3, "qualidade_pos": 12, "qualidade_neg": 3,
    "ambiente_pos": 6, "ambiente_neg": 2, "misto_entrega": 2, "misto_fila": 1, "neutro": 6,
    "grave_saude": 0.8, "grave_cobranca": 0.8, "grave_golpe": 0.5,
}


def pesos(loja: str, semana: int, semanas: int) -> dict:
    """Chance de cada tipo de comentário. t vai de 0 (semana mais antiga) a 1 (a mais recente)."""
    p, t = dict(BASE), semana / max(semanas - 1, 1)
    if loja == "Loja Centro":    # problema que CRESCE: entregas
        p["entrega_neg"] = 2 + 45 * t
        p["entrega_pos"] = 10 - 8 * t
        p["grave_golpe"] = 0.2 + 2.5 * t
    elif loja == "Loja Norte":   # problema que SOME: filas
        p["espera_neg"] = 1 + 40 * (1 - t)
        p["espera_pos"] = 2 + 8 * t
        p["atend_pos"] = 8 + 10 * t
    else:                        # Loja Sul: estável e bem avaliada
        p["qualidade_pos"], p["atend_neg"], p["preco_neg"] = 18, 1.5, 5
    return p


def main() -> None:
    parser = argparse.ArgumentParser(description="Gera dados de demonstração.")
    parser.add_argument("--remover", action="store_true", help="só apaga os dados de demonstração")
    parser.add_argument("--semanas", type=int, default=8)
    parser.add_argument("--semente", type=int, default=42, help="mesma semente = mesmos dados")
    args = parser.parse_args()

    removidos = database.remover_dados_demo(LOJAS)
    if args.remover:
        print(f"{removidos} feedbacks de demonstração removidos.")
        return

    rng, agora, total = random.Random(args.semente), datetime.now(timezone.utc), 0
    for loja in LOJAS:
        for semana in range(args.semanas):
            p = pesos(loja, semana, args.semanas)
            for _ in range(rng.randint(10, 16)):
                sentimento, urgencia, emocao, aspectos, textos = TIPOS[rng.choices(list(p), weights=list(p.values()))[0]]
                texto = rng.choice(textos)
                dias_atras = (args.semanas - 1 - semana) * 7 + rng.randint(0, 6)
                quando = (agora - timedelta(days=dias_atras)).replace(
                    hour=rng.randint(8, 21), minute=rng.randint(0, 59), second=rng.randint(0, 59))
                if quando > agora:  # hoje, mas em um horário que ainda não chegou
                    quando = agora - timedelta(minutes=rng.randint(1, 120))
                temas = ", ".join(nome_tema(t) for t, _ in aspectos)
                database.salvar_feedback(
                    loja=loja,
                    canal=rng.choice(CANAIS),
                    comentario=texto,
                    sentimento=sentimento,
                    urgencia=urgencia,
                    emocao=emocao,
                    resumo=f"Comentário {sentimento} sobre {temas} (urgência {urgencia}): {texto}",
                    precisa_revisao=sentimento == "negativo" or urgencia == "alta",
                    fonte_analise="demo",
                    aspectos=[{"tema": t, "sentimento": s} for t, s in aspectos],
                    criado_em=quando.strftime("%Y-%m-%d %H:%M:%S"),
                )
                total += 1
    print(f"{total} feedbacks de demonstração criados em {len(LOJAS)} lojas ({args.semanas} semanas).")


if __name__ == "__main__":
    main()