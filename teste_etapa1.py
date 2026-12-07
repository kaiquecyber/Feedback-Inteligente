import os

# Antes de importar o backend: usa um banco só para testes (apague teste.db para zerar)
os.environ.setdefault("FEEDBACK_DB", "teste.db")

from backend import database
from backend.agents.grapy import graph

comentarios = [
    "Adorei o atendimento, foi muito rápido!",
    "O produto é ótimo, mas a entrega atrasou uma semana.",
    "Passei mal depois de comer aí e ninguém me atendeu. Vou ao Procon.",
    "Chegou na quinta-feira.",
]

for texto in comentarios:
    r = graph.invoke({"comment": texto, "store": "Loja Teste", "channel": "teste"})
    print(f"\n> {texto}")
    print(f"  sentimento : {r['sentiment']}  (analisado por: {r['analysis_source']})")
    print(f"  urgência   : {r['urgency']}   emoção: {r['emotion']}")
    print(f"  aspectos   : {r['aspects']}")
    print(f"  revisão?   : {r['needs_review']}   id no banco: {r['feedback_id']}")

print("\nLojas no banco de teste:", database.listar_lojas())
print("Feedbacks para revisar:", len(database.listar_feedbacks(so_revisao=True)))