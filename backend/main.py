#Importando  a classe FastAPI da biblioteca fastapi

from fastapi import FastAPI

#Importando a classe BaseModel e Field da biblioteca pydantic, que são usadas para definir modelos de dados e validação de entrada na API.
from pydantic import BaseModel, Field

from backend.agents.grapy import graph
#Aqui estamos criando a nossa aplicação FastAPI e definindo algumas informações básicas sobre ela, como título, descrição e versão.

#e a APP guarda o objeto que representa a API, que será usado para definir rotas e lidar com solicitações HTTP.
app = FastAPI(
    title="Feedback Inteligente com IA",
    description="API para analisar e processar feedbacks de clientes.",
    version="1.0.0",
)

from fastapi.middleware.cors import CORSMiddleware

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://127.0.0.1:5500", "http://localhost:5500"],
    allow_methods=["GET", "POST"],
    allow_headers=["Content-Type"],
)

#Aqui estamos definindo um modelo de dados chamado FeedbackRequest usando a classe BaseModel do Pydantic. Esse modelo representa a estrutura esperada para os dados de feedback que serão enviados para a API. Ele possui um campo chamado comentario, que é uma string com restrições de tamanho mínimo (2 caracteres) e máximo (2000 caracteres). O Field é usado para definir essas restrições.
class FeedbackRequest(BaseModel):
    comentario: str = Field(min_length=2, max_length=2000)

class FeedbackResponse(BaseModel):
    message: str
    comentario_recebido: str
    quantidade_caracteres: int
    sentimento: str
    resumo: str
    precisa_revisao: bool


@app.get("/")
#Aqui estamos definindo uma rota GET para o endpoint raiz ("/") da API. Quando um cliente fizer uma solicitação GET para esse endpoint, a função inicio() será executada e retornará uma mensagem de boas-vindas.
def inicio():
    #O FastAPI transforma esse resultado em uma resposta JSON para quem fez a requisição.
    return {
        "message": "Bem-vindo à API de Feedback Inteligente com IA!"
    }


@app.get("/health")
def verificar_saude():
    #O FastAPI transforma esse resultado em uma resposta JSON para quem fez a requisição.
    return{
        "status": "online",
        "projeto": "Feedback Inteligente com IA",
    }

@app.post("/feedback", response_model=FeedbackResponse)
def receber_feedback(dados: FeedbackRequest):
    comentario = dados.comentario

    # Entrega o comentário ao LangGraph; ele devolve o state final
    resultado = graph.invoke({"comment": comentario})

    return FeedbackResponse(
        message="Feedback analisado com sucesso!",
        comentario_recebido=comentario,
        quantidade_caracteres=len(comentario),
        sentimento=resultado["sentiment"],
        resumo=resultado["summary"],
        precisa_revisao=resultado["needs_review"],
    )

