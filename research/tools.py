"""The research functions as LangChain tools, for an agent that picks its own tools.

The research nodes call the functions directly (each worker knows which source it reads); these
wrappers keep the tools usable by a tool-calling model without changing the functions.
"""

from langchain_core.tools import StructuredTool

from research.search import SearchProvider, SearchResult


def web_search_tool(provider: SearchProvider, k: int = 5) -> StructuredTool:
    async def web_search(query: str) -> list[SearchResult]:
        """Search the web. Returns titles, URLs and short snippets."""
        return await provider.search(query, k)

    return StructuredTool.from_function(coroutine=web_search, name="web_search")
