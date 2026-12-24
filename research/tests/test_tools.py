import httpx
import pytest

from research.chunks import chunk_text
from research.fetch import fetch_page, is_public_web_url, normalise_url
from research.github import find_repositories
from research.papers import find_papers
from research.search import SearxngSearch

pytestmark = pytest.mark.anyio


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


def client(
    handler: httpx.MockTransport | None = None, **routes: httpx.Response
) -> httpx.AsyncClient:
    """A client whose responses come from `routes` (by path), not the network."""

    def answer(request: httpx.Request) -> httpx.Response:
        return routes.get(request.url.path.strip("/").replace("/", "_"), httpx.Response(404))

    return httpx.AsyncClient(transport=handler or httpx.MockTransport(answer))


def test_paragraphs_are_packed_into_chunks_and_long_ones_are_cut() -> None:
    text = "one\n\ntwo\n\n" + "x" * 25

    assert chunk_text(text, max_chars=10) == ["one\ntwo", "x" * 10, "x" * 10, "x" * 5]


def test_urls_are_normalised_without_tracking_parameters() -> None:
    url = "HTTPS://www.Example.com:443/a/?utm_source=x&page=2#top"

    assert normalise_url(url) == "https://example.com/a?page=2"


@pytest.mark.parametrize(
    ("url", "public"),
    [
        ("https://docs.python.org/3/", True),
        ("http://localhost:8000/", False),
        ("http://127.0.0.1/", False),
        ("http://10.0.0.5/admin", False),
        ("http://169.254.169.254/latest/meta-data", False),
        ("http://printer.local/", False),
        ("file:///etc/passwd", False),
    ],
)
def test_only_public_web_addresses_are_fetched(url: str, public: bool) -> None:
    assert is_public_web_url(url) is public


async def test_a_page_keeps_its_title_and_main_text() -> None:
    html = (
        "<html><head><title>Interrupts</title></head><body><nav>Home | Docs</nav>"
        "<article><h1>Interrupts</h1><p>"
        + "An interrupt pauses the graph until a person answers. " * 5
        + "</p></article></body></html>"
    )
    page_client = client(page=httpx.Response(200, text=html, headers={"content-type": "text/html"}))

    page = await fetch_page(page_client, "https://example.com/page")

    assert page is not None
    assert page.title == "Interrupts"
    assert "pauses the graph" in page.text
    assert "Home | Docs" not in page.text


async def test_pages_that_cannot_be_read_are_skipped() -> None:
    pdf = httpx.Response(200, content=b"%PDF", headers={"content-type": "application/pdf"})
    huge = httpx.Response(200, content=b"x" * 4_000_001, headers={"content-type": "text/html"})
    pages = client(pdf=pdf, huge=huge)

    assert await fetch_page(pages, "https://example.com/pdf") is None
    assert await fetch_page(pages, "https://example.com/huge") is None
    assert await fetch_page(pages, "https://example.com/missing") is None
    assert await fetch_page(pages, "http://localhost/secret") is None


async def test_searxng_results_become_search_results() -> None:
    results = {
        "results": [
            {"title": "A", "url": "https://a.test", "content": "about a"},
            {"title": "No url"},
            {"title": "B", "url": "https://b.test"},
        ]
    }
    search = SearxngSearch(client(search=httpx.Response(200, json=results)), "http://searx/")

    found = await search.search("q", k=5)

    assert [(r.url, r.snippet) for r in found] == [
        ("https://a.test", "about a"),
        ("https://b.test", ""),
    ]


async def test_arxiv_entries_become_pages_of_their_abstracts() -> None:
    feed = """<feed xmlns="http://www.w3.org/2005/Atom"><entry>
        <id>http://arxiv.org/abs/2401.00001v1</id><title>Graphs
        that pause</title><summary> We study  interrupts. </summary></entry></feed>"""
    papers = client(api_query=httpx.Response(200, text=feed))

    found = await find_papers(papers, "interrupts", k=3)

    assert [(p.url, p.title, p.text) for p in found] == [
        ("http://arxiv.org/abs/2401.00001v1", "Graphs that pause", "We study interrupts.")
    ]


async def test_github_repositories_are_read_through_their_readmes() -> None:
    def answer(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/search/repositories":
            assert request.url.params["q"] == "lib in:name,description,readme"
            repo = {
                "full_name": "o/r",
                "html_url": "https://github.com/o/r",
                "description": "A lib",
            }
            return httpx.Response(200, json={"items": [repo]})
        assert request.headers["accept"] == "application/vnd.github.raw+json"
        return httpx.Response(200, text="# r\nUse it like this.")

    found = await find_repositories(client(httpx.MockTransport(answer)), "lib", k=1)

    assert [(p.url, p.title, p.text) for p in found] == [
        ("https://github.com/o/r", "o/r", "A lib\n\n# r\nUse it like this.")
    ]
