"""GitHub: repositories that match a query, read through their READMEs."""

import httpx

from research.fetch import MAX_TEXT_CHARS, Page

API = "https://api.github.com"
# Match words in READMEs too: name and description alone rarely hold every word of a query.
SEARCH_IN = "in:name,description,readme"


def _headers(token: str, accept: str) -> dict[str, str]:
    headers = {"Accept": accept, "X-GitHub-Api-Version": "2022-11-28"}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    return headers


async def find_repositories(
    client: httpx.AsyncClient, query: str, k: int, token: str = ""
) -> list[Page]:
    """The best-matching repositories, as pages: description plus README."""
    response = await client.get(
        f"{API}/search/repositories",
        params={"q": f"{query} {SEARCH_IN}", "per_page": k},
        headers=_headers(token, "application/vnd.github+json"),
    )
    if response.status_code != 200:
        return []
    pages = []
    for repo in response.json().get("items", [])[:k]:
        readme = await client.get(
            f"{API}/repos/{repo['full_name']}/readme",
            headers=_headers(token, "application/vnd.github.raw+json"),
        )
        text = f"{repo.get('description') or ''}\n\n{readme.text if readme.is_success else ''}"
        pages.append(
            Page(url=repo["html_url"], title=repo["full_name"], text=text.strip()[:MAX_TEXT_CHARS])
        )
    return [page for page in pages if page.text]
