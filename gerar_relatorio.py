"""Gera o relatório semanal em PDF na pasta relatorios/ (leva alguns segundos: o modelo escreve o texto).

    python gerar_relatorio.py
    python gerar_relatorio.py --loja-id 1
"""
import argparse
from datetime import date
from pathlib import Path

from backend.relatorio import gerar_relatorio_pdf


def main() -> None:
    parser = argparse.ArgumentParser(description="Gera o relatório semanal em PDF.")
    parser.add_argument("--loja-id", type=int, default=None, help="só uma loja (veja os ids em /lojas)")
    args = parser.parse_args()

    pdf = gerar_relatorio_pdf(loja_id=args.loja_id)
    pasta = Path("relatorios")
    pasta.mkdir(exist_ok=True)
    sufixo = f"-loja{args.loja_id}" if args.loja_id is not None else ""
    destino = pasta / f"relatorio-{date.today():%Y-%m-%d}{sufixo}.pdf"
    destino.write_bytes(pdf)
    print("Relatório salvo em", destino)


if __name__ == "__main__":
    main()