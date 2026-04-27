"""LangGraph StateGraph wiring: scraper → cleaner → generator → validator."""
from __future__ import annotations

from langgraph.graph import StateGraph, END

from agents.cleaner import cleaner_node
from agents.generator import generator_node
from agents.scraper import scraper_node
from agents.state import PipelineState
from agents.validator import validator_node


def build_graph():
    """Build and compile the pipeline graph."""
    g = StateGraph(PipelineState)
    g.add_node("scraper", scraper_node)
    g.add_node("cleaner", cleaner_node)
    g.add_node("generator", generator_node)
    g.add_node("validator", validator_node)

    g.set_entry_point("scraper")
    g.add_edge("scraper", "cleaner")
    g.add_edge("cleaner", "generator")
    g.add_edge("generator", "validator")
    g.add_edge("validator", END)

    return g.compile()


# Compile once at import so FastAPI workers share the graph.
GRAPH = build_graph()
