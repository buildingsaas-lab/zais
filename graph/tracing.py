"""LangSmith tracing: on when an API key is configured, off otherwise."""

import os


def run_name(topic_id: str, video_id: str | None, node: str) -> str:
    """`{topic_id}/{video_id}/{node}`; topic-level nodes have no video, shown as `-`."""
    return f"{topic_id}/{video_id or '-'}/{node}"


def configure_tracing(api_key: str, project: str) -> bool:
    """Turn LangSmith tracing on for this process if there is a key. Returns whether it is on."""
    if not api_key:
        return False
    os.environ["LANGSMITH_TRACING"] = "true"
    os.environ["LANGSMITH_API_KEY"] = api_key
    os.environ["LANGSMITH_PROJECT"] = project
    return True
