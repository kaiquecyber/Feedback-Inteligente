from langgraph.graph import StateGraph, START, END
from .state import FeedbackState
from .nodes import (
    clean_text,
    analyze_feedback,
    flag_for_review,
    route_after_analysis,
    build_summary,
    save_to_db,
    route_after_save,
    send_alert,
)

builder = StateGraph(FeedbackState)

# Nodes
builder.add_node("clean_text", clean_text)
builder.add_node("analyze_feedback", analyze_feedback)
builder.add_node("flag_for_review", flag_for_review)
builder.add_node("build_summary", build_summary)
builder.add_node("save_to_db", save_to_db)
builder.add_node("send_alert", send_alert)

# Edges fixas
builder.add_edge(START, "clean_text")
builder.add_edge("clean_text", "analyze_feedback")

# Edge condicional: depois de analisar, o grafo escolhe o caminho
builder.add_conditional_edges(
    "analyze_feedback",
    route_after_analysis,
    {"revisar": "flag_for_review", "seguir": "build_summary"},
)

builder.add_edge("flag_for_review", "build_summary")
builder.add_edge("build_summary", "save_to_db")
# Depois de salvar: urgência alta dispara o alerta; o resto termina aqui
builder.add_conditional_edges(
    "save_to_db",
    route_after_save,
    {"alertar": "send_alert", "fim": END},
)
builder.add_edge("send_alert", END)

graph = builder.compile()