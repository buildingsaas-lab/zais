"""Papers: arXiv search, read through their abstracts (no PDFs)."""

import xml.etree.ElementTree as ET

import httpx

from research.fetch import Page

API = "https://export.arxiv.org/api/query"
ATOM = {"atom": "http://www.w3.org/2005/Atom"}


async def find_papers(client: httpx.AsyncClient, query: str, k: int) -> list[Page]:
    response = await client.get(
        API, params={"search_query": f"all:{query}", "max_results": k, "sortBy": "relevance"}
    )
    if response.status_code != 200:
        return []
    pages = []
    for entry in ET.fromstring(response.text).findall("atom:entry", ATOM):
        url = (entry.findtext("atom:id", "", ATOM) or "").strip()
        title = " ".join((entry.findtext("atom:title", "", ATOM) or "").split())
        abstract = " ".join((entry.findtext("atom:summary", "", ATOM) or "").split())
        if url and abstract:
            pages.append(Page(url=url, title=title, text=abstract))
    return pages
