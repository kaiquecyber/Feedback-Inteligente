"""Importa um CSV de feedbacks para o banco, sem o limite de linhas da API.

Uso (na pasta raiz do projeto):
    python importar_csv.py exemplo_feedbacks.csv
    python importar_csv.py comentarios.csv --loja "Loja Centro"

Colunas: comentario (obrigatória), loja, canal, data (opcionais).
"""
import argparse
from pathlib import Path

from backend.importacao import importar_csv
from backend.schemas import LOJA_PADRAO


def main() -> None:
    parser = argparse.ArgumentParser(description="Importa feedbacks de um CSV.")
    parser.add_argument("arquivo", type=Path, help="caminho do arquivo .csv")
    parser.add_argument("--loja", default=LOJA_PADRAO, help="loja usada nas linhas sem coluna 'loja'")
    argumentos = parser.parse_args()

    def mostrar_progresso(atual: int, total: int) -> None:
        print(f"\rAnalisando {atual}/{total}...", end="", flush=True)

    resumo = importar_csv(
        argumentos.arquivo.read_bytes(),
        loja_padrao=argumentos.loja,
        limite=None,
        progresso=mostrar_progresso,
    )
    print(f"\nImportados: {resumo['importados']} | Ignorados: {resumo['ignorados']}")
    for erro in resumo["erros"]:
        print(" -", erro)


if __name__ == "__main__":
    main()