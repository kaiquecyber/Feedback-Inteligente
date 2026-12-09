# Importando a classe FastAPI da biblioteca fastapi
from fastapi import FastAPI, File, HTTPException, Query, Response, UploadFile
from fastapi.middleware.cors import CORSMiddleware

from backend import database, relatorio
from backend.agents.grapy import graph
from backend.importacao import importar_csv
from backend.schemas import (
    LOJA_PADRAO,
    FeedbackItem,
    FeedbackRequest,
    FeedbackResponse,
    LoteResponse,
    Sentimento,
)

TAMANHO_MAXIMO_CSV = 1_000_000  # 1 MB

# Aqui estamos criando a nossa aplicação FastAPI e definindo informações básicas sobre ela.
# A variável app guarda o objeto que representa a API, usado para definir rotas.
app = FastAPI(
    title="Feedback Inteligente com IA",
    description="API para analisar, guardar e consultar feedbacks de clientes.",
    version="1.1.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://127.0.0.1:5500", "http://localhost:5500"],
    allow_methods=["GET", "POST"],
    allow_headers=["Content-Type"],
)


@app.get("/")
def inicio():
    # O FastAPI transforma esse resultado em uma resposta JSON.
    return {"message": "Bem-vindo à API de Feedback Inteligente com IA!"}


@app.get("/health")
def verificar_saude():
    return {
        "status": "online",
        "projeto": "Feedback Inteligente com IA",
    }


@app.post("/feedback", response_model=FeedbackResponse)
def receber_feedback(dados: FeedbackRequest):
    # Entrega o comentário (e a loja/canal) ao LangGraph; ele devolve o state final,
    # já com a análise feita e o feedback salvo no banco.
    resultado = graph.invoke(
        {"comment": dados.comentario, "store": dados.loja, "channel": dados.canal}
    )

    return FeedbackResponse(
        message="Feedback analisado com sucesso!",
        comentario_recebido=dados.comentario,
        quantidade_caracteres=len(dados.comentario),
        sentimento=resultado["sentiment"],
        resumo=resultado["summary"],
        precisa_revisao=resultado["needs_review"],
        id=resultado["feedback_id"],
        loja=dados.loja,
        canal=dados.canal,
        aspectos=resultado["aspects"],
        urgencia=resultado["urgency"],
        emocao=resultado["emotion"],
        fonte_analise=resultado["analysis_source"],
    )


@app.post("/feedback/lote", response_model=LoteResponse)
def importar_feedbacks_em_lote(
    arquivo: UploadFile = File(...),
    loja: str = Query(LOJA_PADRAO, max_length=80, description="Loja das linhas sem coluna 'loja'"),
):
    conteudo = arquivo.file.read()
    if len(conteudo) > TAMANHO_MAXIMO_CSV:
        raise HTTPException(status_code=413, detail="Arquivo maior que 1 MB.")
    try:
        resumo = importar_csv(conteudo, loja_padrao=loja.strip() or LOJA_PADRAO)
    except ValueError as erro:
        raise HTTPException(status_code=400, detail=str(erro))
    return LoteResponse(message="Importação concluída.", **resumo)


@app.get("/lojas")
def lojas():
    return database.listar_lojas()


@app.get("/feedbacks", response_model=list[FeedbackItem])
def feedbacks(
    loja_id: int | None = None,
    sentimento: Sentimento | None = None,
    so_revisao: bool = False,
    dias: int | None = Query(None, ge=1, le=365),
    limite: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
):
    return database.listar_feedbacks(
        loja_id=loja_id,
        sentimento=sentimento,
        so_revisao=so_revisao,
        dias=dias,
        limite=limite,
        offset=offset,
    )


@app.get("/metricas")
def metricas(loja_id: int | None = None, dias: int = Query(30, ge=1, le=365)):
    return database.metricas(loja_id=loja_id, dias=dias)


@app.get("/relatorio/semanal")
def relatorio_semanal(loja_id: int | None = None):
    try:
        pdf = relatorio.gerar_relatorio_pdf(loja_id=loja_id)
    except ImportError:
        raise HTTPException(status_code=501, detail="Falta instalar o reportlab: python -m pip install reportlab")
    return Response(
        content=pdf,
        media_type="application/pdf",
        headers={"Content-Disposition": 'inline; filename="relatorio-semanal.pdf"'},
    )