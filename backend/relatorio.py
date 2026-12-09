"""Relatório semanal em PDF: os NÚMEROS vêm do banco; o TEXTO de análise vem do modelo
(com um plano B por regras, se o modelo falhar)."""
import io
import json
import logging
from datetime import datetime, timedelta
from xml.sax.saxutils import escape

import ollama
from pydantic import BaseModel

from backend import database
from backend.agents.nodes import MODELO
from backend.schemas import nome_tema

logger = logging.getLogger(__name__)

PROMPT = """Você escreve o resumo semanal de feedbacks de clientes para o dono de uma loja.
Você receberá os dados da semana em JSON e deve responder em português, com listas curtas:
- melhorou: até 3 frases sobre o que melhorou em relação à semana anterior;
- piorou: até 3 frases sobre o que piorou;
- acoes: exatamente 3 ações práticas e específicas para a próxima semana.
Use SOMENTE números e fatos que estão nos dados. Não invente lojas, temas ou valores.
Se não houver nada para uma lista, devolva a lista vazia."""


class ResumoSemanal(BaseModel):
    melhorou: list[str]
    piorou: list[str]
    acoes: list[str]


# ---------------------------------------------------------------------------
# 1) Dados (do banco)
# ---------------------------------------------------------------------------
def montar_dados(loja_id: int | None = None, dias: int = 7) -> dict:
    atual = database.metricas(loja_id=loja_id, dias=dias)
    janela = database.metricas(loja_id=loja_id, dias=2 * dias)  # semana atual + a anterior
    r, j = atual["resumo"], janela["resumo"]
    # semana anterior = janela de 14 dias menos a semana atual
    antes = {k: j[k] - r[k] for k in ("total", "positivos", "negativos")}
    antes["indice"] = database.indice_sentimento(antes["positivos"], antes["negativos"], antes["total"])

    neg_agora = {t["tema"]: t["negativos"] for t in atual["temas"]}
    temas = []
    for t in janela["temas"]:
        agora = neg_agora.get(t["tema"], 0)
        anterior = t["negativos"] - agora
        if agora or anterior:
            temas.append({"tema": t["tema"], "agora": agora, "antes": anterior})
    temas.sort(key=lambda x: (-x["agora"], x["antes"]))

    por_loja_14 = {l["loja"]: l for l in janela["lojas"]}
    lojas = []
    for l in atual["lojas"]:
        j14 = por_loja_14[l["loja"]]
        lojas.append({
            "loja": l["loja"], "total": l["total"], "indice": l["indice"],
            "indice_antes": database.indice_sentimento(
                j14["positivos"] - l["positivos"], j14["negativos"] - l["negativos"], j14["total"] - l["total"]),
        })

    nome = "Todas as lojas"
    if loja_id is not None:
        nome = next((l["nome"] for l in database.listar_lojas() if l["id"] == loja_id), f"Loja {loja_id}")
    fim = datetime.now()
    return {
        "loja": nome,
        "inicio": (fim - timedelta(days=dias - 1)).strftime("%d/%m/%Y"),
        "fim": fim.strftime("%d/%m/%Y"),
        "atual": r, "antes": antes, "temas": temas, "lojas": lojas,
        "atencao": database.listar_feedbacks(loja_id=loja_id, so_revisao=True, dias=dias, limite=5),
    }


# ---------------------------------------------------------------------------
# 2) Texto de análise (modelo, com plano B)
# ---------------------------------------------------------------------------
def _fatos(d: dict) -> dict:
    r, a = d["atual"], d["antes"]
    return {
        "periodo": f"{d['inicio']} a {d['fim']}", "loja": d["loja"],
        "feedbacks": r["total"], "feedbacks_semana_anterior": a["total"],
        "indice_sentimento": r["indice"], "indice_semana_anterior": a["indice"],
        "para_revisao": r["para_revisao"],
        "temas_negativos": [
            {"tema": nome_tema(t["tema"]), "esta_semana": t["agora"], "semana_anterior": t["antes"]}
            for t in d["temas"][:6]
        ],
        "lojas": [{"loja": l["loja"], "indice": l["indice"], "indice_semana_anterior": l["indice_antes"]} for l in d["lojas"]],
        "casos_graves": [f["comentario"][:200] for f in d["atencao"]],
    }


def _resumo_por_regras(d: dict) -> ResumoSemanal:
    r, a = d["atual"], d["antes"]
    melhorou, piorou = [], []
    if r["indice"] is not None and a["indice"] is not None:
        if r["indice"] > a["indice"]:
            melhorou.append(f"O índice de sentimento subiu de {a['indice']} para {r['indice']}.")
        elif r["indice"] < a["indice"]:
            piorou.append(f"O índice de sentimento caiu de {a['indice']} para {r['indice']}.")
    for t in d["temas"]:
        if t["agora"] < t["antes"]:
            melhorou.append(f"Reclamações sobre {nome_tema(t['tema'])} caíram de {t['antes']} para {t['agora']}.")
        elif t["agora"] > t["antes"]:
            piorou.append(f"Reclamações sobre {nome_tema(t['tema'])} subiram de {t['antes']} para {t['agora']}.")
    acoes = [
        f"Investigar a causa das reclamações sobre {nome_tema(t['tema'])} ({t['agora']} nesta semana)."
        for t in d["temas"] if t["agora"] > t["antes"]
    ][:2]
    if r["para_revisao"]:
        acoes.append(f"Responder aos {r['para_revisao']} comentários marcados para revisão.")
    return ResumoSemanal(melhorou=melhorou[:3], piorou=piorou[:3], acoes=acoes[:3])


def escrever_resumo(d: dict) -> tuple[ResumoSemanal, str]:
    """Devolve (resumo, quem escreveu): o nome do modelo ou 'regras'."""
    if d["atual"]["total"] == 0:
        return ResumoSemanal(melhorou=[], piorou=[], acoes=[]), "regras"
    try:
        resposta = ollama.chat(
            model=MODELO,
            messages=[
                {"role": "system", "content": PROMPT},
                {"role": "user", "content": json.dumps(_fatos(d), ensure_ascii=False)},
            ],
            format=ResumoSemanal.model_json_schema(),
            options={"temperature": 0.2},
        )
        r = ResumoSemanal.model_validate_json(resposta["message"]["content"])
        return ResumoSemanal(melhorou=r.melhorou[:3], piorou=r.piorou[:3], acoes=r.acoes[:3]), MODELO
    except Exception as erro:
        logger.warning("Falha ao escrever o resumo com o modelo (%s). Usando regras.", erro)
        return _resumo_por_regras(d), "regras"


# ---------------------------------------------------------------------------
# 3) PDF
# ---------------------------------------------------------------------------
def _delta(agora: int, antes: int) -> str:
    d = agora - antes
    return f"+{d}" if d > 0 else str(d)


def _indice(valor: int | None) -> str:
    return "-" if valor is None else f"{valor:+d}"


def gerar_pdf(d: dict, resumo: ResumoSemanal, quem_escreveu: str) -> bytes:
    # Importado aqui para a API subir mesmo se o reportlab não estiver instalado
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
    from reportlab.lib.units import cm
    from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

    azul, cinza, linha = colors.HexColor("#1f4e79"), colors.HexColor("#566676"), colors.HexColor("#cbd5dd")
    base = getSampleStyleSheet()
    h1 = ParagraphStyle("h1", parent=base["Title"], alignment=0, textColor=azul, fontSize=20)
    h2 = ParagraphStyle("h2", parent=base["Heading2"], textColor=azul, spaceBefore=14)
    corpo = ParagraphStyle("corpo", parent=base["BodyText"], fontSize=10, leading=14)
    pequeno = ParagraphStyle("pequeno", parent=corpo, fontSize=8, textColor=cinza)

    def p(texto, estilo=corpo):
        return Paragraph(escape(str(texto)), estilo)  # escape: o texto dos clientes pode ter < ou &

    def tabela(linhas, larguras):
        t = Table(linhas, colWidths=[x * cm for x in larguras], repeatRows=1)
        t.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, 0), azul), ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
            ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"), ("FONTSIZE", (0, 0), (-1, -1), 9),
            ("GRID", (0, 0), (-1, -1), 0.4, linha), ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
            ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#f4f7f9")]),
            ("ALIGN", (1, 1), (-1, -1), "CENTER"),
        ]))
        return t

    r, a = d["atual"], d["antes"]
    el = [p("Relatório semanal de feedbacks", h1), p(f"{d['loja']}  |  {d['inicio']} a {d['fim']}", pequeno), Spacer(1, 10)]

    if r["total"] == 0:
        el.append(p("Nenhum feedback recebido neste período."))
    else:
        kpis = Table(
            [["Feedbacks", "Índice de sentimento", "Negativos", "Para revisão"],
             [f"{r['total']} (antes: {a['total']})", f"{_indice(r['indice'])} (antes: {_indice(a['indice'])})",
              f"{round(100 * r['negativos'] / r['total'])}%", str(r["para_revisao"])]],
            colWidths=[4.25 * cm] * 4,
        )
        kpis.setStyle(TableStyle([
            ("BOX", (0, 0), (-1, -1), 0.6, linha), ("INNERGRID", (0, 0), (-1, -1), 0.4, linha),
            ("FONTSIZE", (0, 0), (-1, 0), 8), ("TEXTCOLOR", (0, 0), (-1, 0), cinza),
            ("FONTNAME", (0, 1), (-1, 1), "Helvetica-Bold"), ("FONTSIZE", (0, 1), (-1, 1), 11),
            ("TOPPADDING", (0, 0), (-1, -1), 7), ("BOTTOMPADDING", (0, 0), (-1, -1), 7),
        ]))
        el.append(kpis)

        for titulo, itens in (("O que melhorou", resumo.melhorou), ("O que piorou", resumo.piorou),
                              ("Ações recomendadas", resumo.acoes)):
            el.append(p(titulo, h2))
            if itens:
                el.extend(p("- " + item) for item in itens)
            else:
                el.append(p("Nada a destacar nesta semana."))

        if d["temas"]:
            el.append(p("Temas com reclamações", h2))
            el.append(tabela(
                [["Tema", "Negativos nesta semana", "Semana anterior", "Variação"]]
                + [[nome_tema(t["tema"]), t["agora"], t["antes"], _delta(t["agora"], t["antes"])] for t in d["temas"][:8]],
                [6, 4.5, 3.5, 3]))
        if len(d["lojas"]) > 1:
            el.append(p("Comparativo entre lojas", h2))
            el.append(tabela(
                [["Loja", "Feedbacks", "Índice", "Índice anterior"]]
                + [[l["loja"], l["total"], _indice(l["indice"]), _indice(l["indice_antes"])] for l in d["lojas"]],
                [6, 3.5, 3.5, 4]))
        if d["atencao"]:
            el.append(p("Casos que precisam de atenção", h2))
            for f in d["atencao"]:
                el.append(p(f"[{f['urgencia'].upper()}] {f['loja']} - {f['criado_em'][:10]}: {f['comentario']}"))
                el.append(Spacer(1, 4))

    origem = "regras automáticas (o modelo não respondeu)" if quem_escreveu == "regras" else f"modelo {quem_escreveu}"
    el += [Spacer(1, 14), p(f"Números calculados do banco de dados. Texto de análise gerado por: {origem}.", pequeno)]

    buf = io.BytesIO()
    SimpleDocTemplate(buf, pagesize=A4, leftMargin=2 * cm, rightMargin=2 * cm, topMargin=2 * cm,
                      bottomMargin=2 * cm, title="Relatório semanal de feedbacks").build(el)
    return buf.getvalue()


def gerar_relatorio_pdf(loja_id: int | None = None, dias: int = 7) -> bytes:
    dados = montar_dados(loja_id=loja_id, dias=dias)
    resumo, quem = escrever_resumo(dados)
    return gerar_pdf(dados, resumo, quem)