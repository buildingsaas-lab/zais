"""The topic graph: decide the format, research the topic, check the facts, plan the videos.

    assess_topic → decide_format → plan_research → research_worker ×N (parallel)
        → fact_check → [recheck_flagged] → plan_episodes, or plan_shorts (shorts only)

Runs with a checkpointer whose `thread_id` is the job id, so a paused or crashed job carries on
from its last finished node.
"""

from langgraph.checkpoint.base import BaseCheckpointSaver
from langgraph.graph import END, START, StateGraph
from langgraph.graph.state import CompiledStateGraph

from graph.nodes.assess_topic import assess_topic
from graph.nodes.decide_format import decide_format
from graph.nodes.fact_check import after_fact_check, fact_check
from graph.nodes.plan_episodes import plan_episodes
from graph.nodes.plan_research import plan_research, send_to_workers
from graph.nodes.plan_shorts import plan_shorts, plan_step
from graph.nodes.recheck_flagged import recheck_flagged
from graph.nodes.research_worker import research_worker
from graph.state import GraphContext, ResearchTask, TopicState

TopicGraph = CompiledStateGraph[TopicState, GraphContext, TopicState, TopicState]


def build_topic_graph(checkpointer: BaseCheckpointSaver[str]) -> TopicGraph:
    graph = StateGraph(TopicState, context_schema=GraphContext)
    graph.add_node("assess_topic", assess_topic)
    graph.add_node("decide_format", decide_format)
    graph.add_node("plan_research", plan_research)
    # Gets one question (a ResearchTask from `Send`), not the whole state. LangGraph's type hints
    # don't cover a node whose input differs from the state, hence the ignore.
    graph.add_node("research_worker", research_worker, input_schema=ResearchTask)  # type: ignore[call-overload]
    graph.add_node("fact_check", fact_check)
    graph.add_node("recheck_flagged", recheck_flagged)
    graph.add_node("plan_episodes", plan_episodes)
    graph.add_node("plan_shorts", plan_shorts)

    graph.add_edge(START, "assess_topic")
    graph.add_edge("assess_topic", "decide_format")
    graph.add_edge("decide_format", "plan_research")
    graph.add_conditional_edges("plan_research", send_to_workers, ["research_worker"])
    graph.add_edge("research_worker", "fact_check")
    graph.add_conditional_edges(
        "fact_check", after_fact_check, ["recheck_flagged", "plan_episodes", "plan_shorts"]
    )
    graph.add_conditional_edges("recheck_flagged", plan_step, ["plan_episodes", "plan_shorts"])
    graph.add_edge("plan_episodes", END)
    graph.add_edge("plan_shorts", END)
    return graph.compile(checkpointer=checkpointer)
