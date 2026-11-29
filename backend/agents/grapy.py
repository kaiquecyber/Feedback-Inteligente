from langgraph.graph import StateGraph, START, END
from .state import FeedbackState
from .nodes import (
    clean_text,
    classify_sentiment,
    flag_for_review,
    route_after_sentiment,
    build_summary,
)

builder = StateGraph(FeedbackState)

# Nodes
builder.add_node("clean_text", clean_text)
builder.add_node("classify_sentiment", classify_sentiment)
builder.add_node("flag_for_review", flag_for_review)
builder.add_node("build_summary", build_summary)

# Edges fixas
builder.add_edge(START, "clean_text")
builder.add_edge("clean_text", "classify_sentiment")

# Edge condicional: depois de classificar, o grafo escolhe o caminho
builder.add_conditional_edges(
    "classify_sentiment",
    route_after_sentiment,
    {"negativo": "flag_for_review", "outro": "build_summary"},
)

builder.add_edge("flag_for_review", "build_summary")
builder.add_edge("build_summary", END)

graph = builder.compile()