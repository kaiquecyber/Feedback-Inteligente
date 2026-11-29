
# Importa o grafo desenvolvido no backend
from backend.agents.grapy import graph
# Executa o fluxo com um comentário de exemplo
resultado = graph.invoke({
    "comment": "Adorei o produto! A experiência foi excelente."
})

# Exibe o resultado final
print("\nRESULTADO DO GRAFO:")
print(resultado)

# Gera a representação Mermaid do grafo
print("\nESTRUTURA DO GRAFO:")
print(graph.get_graph().draw_mermaid())

for texto in ["Péssimo, o app está lento e cheio de bug", "Adorei, excelente!"]:
    print(graph.invoke({"comment": texto}))