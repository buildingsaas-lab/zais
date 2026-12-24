"""The topic graph: assess the topic, then decide single video or series.

Research, fact check and the episode plan join it in M5. Runs with a checkpointer whose
`thread_id` is the job id, so a paused or crashed job carries on from its last finished node.
"""

from langgraph.checkpoint.base import BaseCheckpointSaver
from langgraph.graph import END, START, StateGraph
from langgraph.graph.state import CompiledStateGraph

from graph.nodes.assess_topic import assess_topic
from graph.nodes.decide_format import decide_format
from graph.state import GraphContext, TopicState

TopicGraph = CompiledStateGraph[TopicState, GraphContext, TopicState, TopicState]


def build_topic_graph(checkpointer: BaseCheckpointSaver[str]) -> TopicGraph:
    graph = StateGraph(TopicState, context_schema=GraphContext)
    graph.add_node("assess_topic", assess_topic)
    graph.add_node("decide_format", decide_format)
    graph.add_edge(START, "assess_topic")
    graph.add_edge("assess_topic", "decide_format")
    graph.add_edge("decide_format", END)
    return graph.compile(checkpointer=checkpointer)
