import csv
import io
import unicodedata
from datetime import datetime

from backend.agents.grapy import graph
from backend.schemas import CANAL_PADRAO, LOJA_PADRAO

# Cada comentário passa pelo modelo local (alguns segundos). Pelo endpoint da API
# limitamos o tamanho do arquivo; para cargas grandes use o script importar_csv.py.
MAX_LINHAS_API = 100
MAX_ERROS_NA_RESPOSTA = 20

FORMATOS_DE_DATA = (
    "%Y-%m-%d %H:%M:%S",
    "%Y-%m-%dT%H:%M:%S",
    "%Y-%m-%d",
    "%d/%m/%Y %H:%M",
    "%d/%m/%Y",
)


def normalizar_data(valor: str | None) -> str | None:
    """Converte a data do CSV para 'AAAA-MM-DD HH:MM:SS'. Vazio -> None (usa 'agora')."""
    if not valor or not valor.strip():
        return None
    for formato in FORMATOS_DE_DATA:
        try:
            return datetime.strptime(valor.strip(), formato).strftime("%Y-%m-%d %H:%M:%S")
        except ValueError:
            continue
    raise ValueError(f"data inválida {valor!r} (use AAAA-MM-DD ou DD/MM/AAAA)")


def _decodificar(conteudo: bytes) -> str:
    try:
        return conteudo.decode("utf-8-sig")  # utf-8-sig remove o BOM que o Excel coloca
    except UnicodeDecodeError:
        return conteudo.decode("latin-1")  # CSVs antigos do Excel em português


def _chave(nome: str) -> str:
    """'Comentário ' -> 'comentario' (cabeçalhos sem acento, minúsculos, sem espaços)."""
    decomposto = unicodedata.normalize("NFD", nome.strip().lower())
    return "".join(c for c in decomposto if unicodedata.category(c) != "Mn")


def importar_csv(
    conteudo: bytes,
    *,
    loja_padrao: str = LOJA_PADRAO,
    limite: int | None = MAX_LINHAS_API,
    progresso=None,
) -> dict:
    """Analisa e salva cada linha do CSV. Devolve um resumo da importação.

    Colunas: comentario (obrigatória), loja, canal, data (opcionais).
    `limite=None` desliga o limite de linhas. `progresso(atual, total)` é opcional.
    Levanta ValueError se o arquivo em si for inválido.
    """
    texto = _decodificar(conteudo)
    try:  # descobre sozinho se o separador é vírgula, ponto e vírgula ou tab
        dialeto = csv.Sniffer().sniff(texto[:2048], delimiters=",;\t")
    except csv.Error:
        dialeto = csv.excel

    leitor = csv.DictReader(io.StringIO(texto), dialect=dialeto)
    if not leitor.fieldnames or "comentario" not in {_chave(c) for c in leitor.fieldnames if c}:
        raise ValueError("O CSV precisa ter uma coluna chamada 'comentario'.")

    linhas = list(leitor)
    if limite is not None and len(linhas) > limite:
        raise ValueError(
            f"O CSV tem {len(linhas)} linhas e o limite aqui é {limite}. "
            "Para arquivos maiores, use o script importar_csv.py."
        )

    importados, erros = 0, []
    for posicao, bruta in enumerate(linhas, start=1):
        numero_da_linha = posicao + 1  # +1 porque a linha 1 do arquivo é o cabeçalho
        # `if k` descarta colunas sem nome; `(v or "")` troca células vazias (None) por ""
        linha = {_chave(k): (v or "").strip() for k, v in bruta.items() if k}

        comentario = " ".join(linha.get("comentario", "").split())
        if not 2 <= len(comentario) <= 2000:
            erros.append(f"Linha {numero_da_linha}: comentário vazio ou fora de 2 a 2000 caracteres.")
        else:
            try:
                entrada = {
                    "comment": comentario,
                    "store": linha.get("loja") or loja_padrao,
                    "channel": linha.get("canal") or CANAL_PADRAO,
                }
                data = normalizar_data(linha.get("data"))
                if data:
                    entrada["created_at"] = data
                graph.invoke(entrada)
                importados += 1
            except Exception as erro:
                erros.append(f"Linha {numero_da_linha}: {erro}")

        if progresso:
            progresso(posicao, len(linhas))

    return {
        "total_linhas": len(linhas),
        "importados": importados,
        "ignorados": len(linhas) - importados,
        "erros": erros[:MAX_ERROS_NA_RESPOSTA],
    }