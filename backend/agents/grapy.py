from langgraph.graph import StateGraph, START, END
from .state import FeedbackState
from .nodes import (
    clean_text,
    analyze_feedback,
    flag_for_review,
    route_after_analysis,
    build_summary,
    save_to_db,
)

builder = StateGraph(FeedbackState)

# Nodes
builder.add_node("clean_text", clean_text)
builder.add_node("analyze_feedback", analyze_feedback)
builder.add_node("flag_for_review", flag_for_review)
builder.add_node("build_summary", build_summary)
builder.add_node("save_to_db", save_to_db)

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
builder.add_edge("save_to_db", END)

graph = builder.compile()