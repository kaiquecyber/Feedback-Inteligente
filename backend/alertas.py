"""Envio de alertas. O Telegram é OPCIONAL: sem as variáveis de ambiente abaixo, nada é enviado
(o alerta continua registrado no banco e aparece no dashboard).

    TELEGRAM_BOT_TOKEN  -> token que o @BotFather entrega
    TELEGRAM_CHAT_ID    -> o id da conversa que vai receber os alertas
"""
import json
import logging
import os
import urllib.request

logger = logging.getLogger(__name__)


def telegram_configurado() -> bool:
    return bool(os.getenv("TELEGRAM_BOT_TOKEN") and os.getenv("TELEGRAM_CHAT_ID"))


def enviar_telegram(texto: str) -> bool:
    """True se a mensagem foi enviada. Nunca levanta erro: um alerta não pode derrubar a API."""
    if not telegram_configurado():
        return False
    url = f"https://api.telegram.org/bot{os.environ['TELEGRAM_BOT_TOKEN']}/sendMessage"
    corpo = json.dumps({"chat_id": os.environ["TELEGRAM_CHAT_ID"], "text": texto[:4000]}).encode()
    pedido = urllib.request.Request(url, data=corpo, headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(pedido, timeout=10) as resposta:
            return resposta.status == 200
    except Exception as erro:
        # Registra só o tipo do erro: a mensagem poderia incluir a URL, que contém o token.
        logger.warning("Falha ao enviar alerta no Telegram (%s).", erro.__class__.__name__)
        return False