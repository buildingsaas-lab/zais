"""A video's script graph: write it, check it, then wait for the person's review.

    write_script → check_coverage → review_script (interrupt)
        approve → END · request changes → write_script (≤ 2 rounds)

Runs with the Postgres checkpointer; the `thread_id` is the write_script job id, so the job can
stop while the script waits for review and carry on when the answer arrives.
"""

from langgraph.checkpoint.base import BaseCheckpointSaver
from langgraph.graph import END, START, StateGraph
from langgraph.graph.state import CompiledStateGraph

from graph.nodes.check_coverage import check_coverage
from graph.nodes.review_script import after_review, review_script
from graph.nodes.write_script import write_script
from graph.state import ScriptContext, ScriptState

ScriptGraph = CompiledStateGraph[ScriptState, ScriptContext, ScriptState, ScriptState]


def build_script_graph(checkpointer: BaseCheckpointSaver[str]) -> ScriptGraph:
    graph = StateGraph(ScriptState, context_schema=ScriptContext)
    graph.add_node("write_script", write_script)
    graph.add_node("check_coverage", check_coverage)
    graph.add_node("review_script", review_script)

    graph.add_edge(START, "write_script")
    graph.add_edge("write_script", "check_coverage")
    graph.add_edge("check_coverage", "review_script")
    graph.add_conditional_edges(
        "review_script",
        after_review,
        {"done": END, "write_script": "write_script", "review_script": "review_script"},
    )
    return graph.compile(checkpointer=checkpointer)
