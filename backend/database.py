import os
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path

# O arquivo do banco fica ao lado deste código. Dá para trocar com a variável de
# ambiente FEEDBACK_DB (útil para testes não sujarem o banco de verdade).
DB_PATH = Path(os.getenv("FEEDBACK_DB", Path(__file__).parent / "feedback.db"))

SCHEMA = """
CREATE TABLE IF NOT EXISTS lojas (
    id        INTEGER PRIMARY KEY AUTOINCREMENT,
    nome      TEXT NOT NULL UNIQUE COLLATE NOCASE,   -- "Loja Centro" = "loja centro"
    criado_em TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS feedbacks (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    loja_id         INTEGER NOT NULL REFERENCES lojas(id),
    canal           TEXT NOT NULL,
    comentario      TEXT NOT NULL,
    sentimento      TEXT NOT NULL,
    urgencia        TEXT NOT NULL,
    emocao          TEXT NOT NULL,
    resumo          TEXT NOT NULL,
    precisa_revisao INTEGER NOT NULL DEFAULT 0,      -- SQLite não tem boolean: 0 ou 1
    fonte_analise   TEXT NOT NULL,                   -- 'llm' ou 'regras'
    criado_em       TEXT NOT NULL                    -- 'AAAA-MM-DD HH:MM:SS' (UTC)
);

-- Um feedback pode citar vários temas ("entrega" ruim, "produto" bom).
-- Em tabela própria, o dashboard consegue fazer GROUP BY tema.
CREATE TABLE IF NOT EXISTS aspectos (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    feedback_id INTEGER NOT NULL REFERENCES feedbacks(id) ON DELETE CASCADE,
    tema        TEXT NOT NULL,
    sentimento  TEXT NOT NULL
);

-- Alertas de urgência alta. enviado_telegram = 1 se a mensagem chegou no Telegram.
CREATE TABLE IF NOT EXISTS alertas (
    id               INTEGER PRIMARY KEY AUTOINCREMENT,
    feedback_id      INTEGER NOT NULL REFERENCES feedbacks(id) ON DELETE CASCADE,
    motivo           TEXT NOT NULL,                  -- 'modelo' ou 'palavra-chave'
    enviado_telegram INTEGER NOT NULL DEFAULT 0,
    criado_em        TEXT NOT NULL
);

-- Índices: deixam as consultas por loja/data e por tema rápidas quando a base crescer
CREATE INDEX IF NOT EXISTS idx_feedbacks_loja_data ON feedbacks(loja_id, criado_em);
CREATE INDEX IF NOT EXISTS idx_aspectos_feedback   ON aspectos(feedback_id);
CREATE INDEX IF NOT EXISTS idx_aspectos_tema       ON aspectos(tema);
"""


def _agora() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")


@contextmanager
def _conectar():
    """Abre uma conexão, confirma (commit) se tudo deu certo, desfaz (rollback) se der erro.

    Uma conexão por operação é o jeito mais simples e seguro com o FastAPI, que
    atende várias requisições ao mesmo tempo em threads diferentes.
    """
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row  # permite acessar colunas por nome: linha["nome"]
    conn.execute("PRAGMA foreign_keys = ON")  # o SQLite só respeita chaves estrangeiras se pedirmos
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def init_db() -> None:
    """Cria as tabelas se ainda não existirem (pode rodar quantas vezes quiser)."""
    with _conectar() as conn:
        conn.executescript(SCHEMA)


def _id_da_loja(conn: sqlite3.Connection, nome: str) -> int:
    """Devolve o id da loja, criando-a se ainda não existir."""
    existente = conn.execute("SELECT id FROM lojas WHERE nome = ?", (nome,)).fetchone()
    if existente:
        return existente["id"]
    # OR IGNORE protege no raro caso de duas requisições criarem a mesma loja ao mesmo tempo
    conn.execute(
        "INSERT OR IGNORE INTO lojas (nome, criado_em) VALUES (?, ?)", (nome, _agora())
    )
    return conn.execute("SELECT id FROM lojas WHERE nome = ?", (nome,)).fetchone()["id"]


def salvar_feedback(
    *,
    loja: str,
    canal: str,
    comentario: str,
    sentimento: str,
    urgencia: str,
    emocao: str,
    resumo: str,
    precisa_revisao: bool,
    fonte_analise: str,
    aspectos: list[dict],
    criado_em: str | None = None,
) -> int:
    """Salva loja + feedback + aspectos numa transação só e devolve o id do feedback."""
    with _conectar() as conn:
        loja_id = _id_da_loja(conn, loja.strip())
        cursor = conn.execute(
            """
            INSERT INTO feedbacks
                (loja_id, canal, comentario, sentimento, urgencia, emocao,
                 resumo, precisa_revisao, fonte_analise, criado_em)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                loja_id, canal, comentario, sentimento, urgencia, emocao,
                resumo, int(precisa_revisao), fonte_analise, criado_em or _agora(),
            ),
        )
        feedback_id = cursor.lastrowid
        conn.executemany(
            "INSERT INTO aspectos (feedback_id, tema, sentimento) VALUES (?, ?, ?)",
            [(feedback_id, a["tema"], a["sentimento"]) for a in aspectos],
        )
    return feedback_id


def listar_lojas() -> list[dict]:
    with _conectar() as conn:
        linhas = conn.execute(
            """
            SELECT l.id, l.nome, COUNT(f.id) AS total_feedbacks
            FROM lojas l
            LEFT JOIN feedbacks f ON f.loja_id = l.id
            GROUP BY l.id
            ORDER BY l.nome
            """
        ).fetchall()
    return [dict(linha) for linha in linhas]


def listar_feedbacks(
    *,
    loja_id: int | None = None,
    sentimento: str | None = None,
    so_revisao: bool = False,
    dias: int | None = None,
    limite: int = 50,
    offset: int = 0,
) -> list[dict]:
    # Montamos só o "esqueleto" do WHERE com textos fixos nossos; os VALORES vão
    # sempre como parâmetros (?), nunca colados na string.
    filtros, parametros = [], []
    if loja_id is not None:
        filtros.append("f.loja_id = ?")
        parametros.append(loja_id)
    if sentimento:
        filtros.append("f.sentimento = ?")
        parametros.append(sentimento)
    if so_revisao:
        filtros.append("f.precisa_revisao = 1")
    if dias is not None:
        filtros.append("f.criado_em >= datetime('now', ?)")
        parametros.append(f"-{int(dias)} days")
    where = ("WHERE " + " AND ".join(filtros)) if filtros else ""
    # Na lista de "atenção" os mais urgentes vêm primeiro; nas demais, os mais recentes.
    ordem = (
        "CASE f.urgencia WHEN 'alta' THEN 0 WHEN 'media' THEN 1 ELSE 2 END, f.criado_em DESC, f.id DESC"
        if so_revisao else "f.criado_em DESC, f.id DESC"
    )

    with _conectar() as conn:
        linhas = conn.execute(
            f"""
            SELECT f.id, l.nome AS loja, f.canal, f.comentario, f.sentimento,
                   f.urgencia, f.emocao, f.resumo, f.precisa_revisao,
                   f.fonte_analise, f.criado_em,
                   EXISTS(SELECT 1 FROM alertas al WHERE al.feedback_id = f.id) AS alertado
            FROM feedbacks f
            JOIN lojas l ON l.id = f.loja_id
            {where}
            ORDER BY {ordem}
            LIMIT ? OFFSET ?
            """,
            (*parametros, limite, offset),
        ).fetchall()

        # Segunda consulta: busca os aspectos de todos os feedbacks da página de uma vez
        aspectos_por_feedback: dict[int, list[dict]] = {linha["id"]: [] for linha in linhas}
        if aspectos_por_feedback:
            marcadores = ",".join("?" * len(aspectos_por_feedback))
            for a in conn.execute(
                f"SELECT feedback_id, tema, sentimento FROM aspectos "
                f"WHERE feedback_id IN ({marcadores})",
                list(aspectos_por_feedback),
            ):
                aspectos_por_feedback[a["feedback_id"]].append(
                    {"tema": a["tema"], "sentimento": a["sentimento"]}
                )

    return [
        {
            **dict(linha),
            "precisa_revisao": bool(linha["precisa_revisao"]),
            "alertado": bool(linha["alertado"]),
            "aspectos": aspectos_por_feedback[linha["id"]],
        }
        for linha in linhas
    ]


def registrar_alerta(feedback_id: int, motivo: str, enviado_telegram: bool) -> None:
    with _conectar() as conn:
        conn.execute(
            "INSERT INTO alertas (feedback_id, motivo, enviado_telegram, criado_em) VALUES (?, ?, ?, ?)",
            (feedback_id, motivo, int(enviado_telegram), _agora()),
        )


def remover_dados_demo(lojas_demo: tuple[str, ...]) -> int:
    """Apaga os feedbacks de demonstração (e, em cascata, aspectos e alertas) e as lojas de demo vazias."""
    with _conectar() as conn:
        removidos = conn.execute("DELETE FROM feedbacks WHERE fonte_analise = 'demo'").rowcount
        conn.executemany(
            "DELETE FROM lojas WHERE nome = ? AND id NOT IN (SELECT loja_id FROM feedbacks)",
            [(nome,) for nome in lojas_demo],
        )
    return removidos


def indice_sentimento(positivos: int, negativos: int, total: int) -> int | None:
    """Índice de sentimento: -100 (só negativos) a +100 (só positivos)."""
    return round(100 * (positivos - negativos) / total) if total else None


def metricas(*, loja_id: int | None = None, dias: int = 30) -> dict:
    """Números do dashboard. Só o comparativo entre lojas ignora o filtro de loja."""
    desde = f"-{int(dias)} days"
    por_loja = "AND f.loja_id = ?" if loja_id is not None else ""
    extra = [loja_id] if loja_id is not None else []
    # No SQLite, (coluna = 'x') vale 1 ou 0: SUM() dessa expressão conta quantas linhas batem.
    with _conectar() as conn:
        resumo = dict(conn.execute(
            f"""
            SELECT COUNT(*) AS total,
                   COALESCE(SUM(f.sentimento = 'positivo'), 0) AS positivos,
                   COALESCE(SUM(f.sentimento = 'negativo'), 0) AS negativos,
                   COALESCE(SUM(f.sentimento = 'neutro'), 0)   AS neutros,
                   COALESCE(SUM(f.precisa_revisao), 0)         AS para_revisao
            FROM feedbacks f
            WHERE f.criado_em >= datetime('now', ?) {por_loja}
            """,
            [desde, *extra],
        ).fetchone())

        por_dia = [dict(r) for r in conn.execute(
            f"""
            SELECT substr(f.criado_em, 1, 10) AS dia,
                   SUM(f.sentimento = 'positivo') AS positivos,
                   SUM(f.sentimento = 'neutro')   AS neutros,
                   SUM(f.sentimento = 'negativo') AS negativos
            FROM feedbacks f
            WHERE f.criado_em >= datetime('now', ?) {por_loja}
            GROUP BY dia ORDER BY dia
            """,
            [desde, *extra],
        )]

        temas = [dict(r) for r in conn.execute(
            f"""
            SELECT a.tema,
                   SUM(a.sentimento = 'positivo') AS positivos,
                   SUM(a.sentimento = 'negativo') AS negativos,
                   COUNT(*) AS total
            FROM aspectos a
            JOIN feedbacks f ON f.id = a.feedback_id
            WHERE f.criado_em >= datetime('now', ?) {por_loja}
            GROUP BY a.tema ORDER BY negativos DESC, total DESC
            """,
            [desde, *extra],
        )]

        lojas = [dict(r) for r in conn.execute(
            """
            SELECT l.nome AS loja, COUNT(f.id) AS total,
                   SUM(f.sentimento = 'positivo') AS positivos,
                   SUM(f.sentimento = 'negativo') AS negativos
            FROM lojas l
            JOIN feedbacks f ON f.loja_id = l.id
            WHERE f.criado_em >= datetime('now', ?)
            GROUP BY l.id ORDER BY l.nome
            """,
            [desde],
        )]

    resumo["indice"] = indice_sentimento(resumo["positivos"], resumo["negativos"], resumo["total"])
    for loja in lojas:
        loja["indice"] = indice_sentimento(loja["positivos"], loja["negativos"], loja["total"])
    return {"dias": dias, "resumo": resumo, "por_dia": por_dia, "temas": temas, "lojas": lojas}


# Roda ao importar o módulo: assim as tabelas existem tanto na API quanto nos scripts de teste.
init_db()