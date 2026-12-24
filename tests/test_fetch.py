"""Tests for the restricted fetcher and the manifest, with a mock transport."""

from __future__ import annotations

import hashlib
from collections.abc import Callable
from datetime import date
from pathlib import Path

import httpx
import pytest

from eleicoes_pt import manifest
from eleicoes_pt.fetch import USER_AGENT, Fetcher, FetchError

HOST = "https://www.sg.mai.gov.pt"
BODY = b"spreadsheet bytes"

Handler = Callable[[httpx.Request], httpx.Response]


class Clock:
    """A fake monotonic clock that advances only when asked to sleep."""

    def __init__(self) -> None:
        self.now = 0.0
        self.slept: list[float] = []

    def time(self) -> float:
        return self.now

    def sleep(self, seconds: float) -> None:
        self.slept.append(seconds)
        self.now += seconds


def make(tmp_path: Path, handler: Handler) -> tuple[Fetcher, Clock, list[httpx.Request]]:
    seen: list[httpx.Request] = []

    def recording(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return handler(request)

    clock = Clock()
    client = httpx.Client(
        transport=httpx.MockTransport(recording), headers={"User-Agent": USER_AGENT}
    )
    fetcher = Fetcher(
        client=client,
        raw_root=tmp_path / "raw",
        sleep=clock.sleep,
        clock=clock.time,
        today=lambda: date(2026, 12, 24),
    )
    return fetcher, clock, seen


def serving(robots: str | None = "", status: int = 200, body: bytes = BODY) -> Handler:
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/robots.txt":
            if robots is None:
                return httpx.Response(404)
            return httpx.Response(200, text=robots)
        return httpx.Response(status, content=body)

    return handler


def test_a_download_is_saved_and_described(tmp_path: Path) -> None:
    fetcher, _, seen = make(tmp_path, serving())
    entry = fetcher.fetch(f"{HOST}/a/file.xlsx", "sgmai/file.xlsx", "SGMAI")
    assert (tmp_path / "raw" / "sgmai" / "file.xlsx").read_bytes() == BODY
    assert entry == manifest.Entry(
        path="sgmai/file.xlsx",
        url=f"{HOST}/a/file.xlsx",
        fetched="2026-12-24",
        bytes=len(BODY),
        sha256=hashlib.sha256(BODY).hexdigest(),
        source="SGMAI",
    )
    assert [r.url.path for r in seen] == ["/robots.txt", "/a/file.xlsx"]
    assert all(r.headers["user-agent"] == USER_AGENT for r in seen)


def test_an_unchanged_file_is_not_requested_again(tmp_path: Path) -> None:
    fetcher, _, seen = make(tmp_path, serving())
    entry = fetcher.fetch(f"{HOST}/f.xlsx", "f.xlsx", "SGMAI")
    seen.clear()
    assert fetcher.fetch(f"{HOST}/f.xlsx", "f.xlsx", "SGMAI", known=entry) is entry
    assert seen == []


def test_a_changed_file_on_disk_is_fetched_again(tmp_path: Path) -> None:
    fetcher, _, seen = make(tmp_path, serving())
    entry = fetcher.fetch(f"{HOST}/f.xlsx", "f.xlsx", "SGMAI")
    (tmp_path / "raw" / "f.xlsx").write_bytes(b"tampered with!!!!")
    seen.clear()
    fetcher.fetch(f"{HOST}/f.xlsx", "f.xlsx", "SGMAI", known=entry)
    assert len(seen) == 1
    assert (tmp_path / "raw" / "f.xlsx").read_bytes() == BODY


@pytest.mark.parametrize(
    "url",
    [
        "http://www.sg.mai.gov.pt/f.xlsx",
        "https://example.org/f.xlsx",
        "https://user:secret@www.sg.mai.gov.pt/f.xlsx",
        "ftp://www.sg.mai.gov.pt/f.xlsx",
        "file:///etc/passwd",
    ],
)
def test_other_schemes_hosts_and_credentials_are_refused(tmp_path: Path, url: str) -> None:
    fetcher, _, seen = make(tmp_path, serving())
    with pytest.raises(FetchError):
        fetcher.fetch(url, "f.xlsx", "SGMAI")
    assert seen == []


@pytest.mark.parametrize("relative", ["../outside.xlsx", "/abs/outside.xlsx", "a/../../x", "."])
def test_a_destination_outside_the_raw_root_is_refused(tmp_path: Path, relative: str) -> None:
    fetcher, _, _ = make(tmp_path, serving())
    with pytest.raises(FetchError, match="escapes"):
        fetcher.fetch(f"{HOST}/f.xlsx", relative, "SGMAI")


def test_robots_disallow_is_obeyed(tmp_path: Path) -> None:
    fetcher, _, _ = make(tmp_path, serving(robots="User-agent: *\nDisallow: /private/\n"))
    with pytest.raises(FetchError, match="robots"):
        fetcher.fetch(f"{HOST}/private/f.xlsx", "f.xlsx", "SGMAI")
    fetcher.fetch(f"{HOST}/public/f.xlsx", "f.xlsx", "SGMAI")


def test_missing_robots_allows_and_an_error_refuses(tmp_path: Path) -> None:
    fetcher, _, _ = make(tmp_path, serving(robots=None))
    fetcher.fetch(f"{HOST}/f.xlsx", "f.xlsx", "SGMAI")

    def broken(request: httpx.Request) -> httpx.Response:
        return httpx.Response(503)

    fetcher, _, _ = make(tmp_path, broken)
    with pytest.raises(FetchError, match="robots"):
        fetcher.fetch(f"{HOST}/f.xlsx", "f.xlsx", "SGMAI")


def test_requests_to_a_host_are_spaced(tmp_path: Path) -> None:
    fetcher, clock, _ = make(tmp_path, serving())
    fetcher.fetch(f"{HOST}/a.xlsx", "a.xlsx", "SGMAI")
    fetcher.fetch(f"{HOST}/b.xlsx", "b.xlsx", "SGMAI")
    assert clock.slept == [2.0, 2.0]  # after robots.txt, then after the first file


def test_crawl_delay_from_robots_raises_the_spacing(tmp_path: Path) -> None:
    fetcher, clock, _ = make(tmp_path, serving(robots="User-agent: *\nCrawl-delay: 10\n"))
    fetcher.fetch(f"{HOST}/a.xlsx", "a.xlsx", "SGMAI")
    assert clock.slept == [10.0]


def test_http_errors_fail_and_leave_no_file(tmp_path: Path) -> None:
    fetcher, _, _ = make(tmp_path, serving(status=404))
    with pytest.raises(FetchError, match="HTTP 404"):
        fetcher.fetch(f"{HOST}/f.xlsx", "f.xlsx", "SGMAI")
    assert not (tmp_path / "raw" / "f.xlsx").exists()


def test_an_empty_body_fails(tmp_path: Path) -> None:
    fetcher, _, _ = make(tmp_path, serving(body=b""))
    with pytest.raises(FetchError, match="empty"):
        fetcher.fetch(f"{HOST}/f.xlsx", "f.xlsx", "SGMAI")


def test_an_oversized_body_fails_and_is_removed(tmp_path: Path) -> None:
    fetcher, _, _ = make(tmp_path, serving(body=b"x" * 100))
    with pytest.raises(FetchError, match="limit"):
        fetcher.fetch(f"{HOST}/f.xlsx", "f.xlsx", "SGMAI", max_bytes=10)
    assert list((tmp_path / "raw").glob("*")) == []


def test_a_redirect_to_an_allowed_host_is_followed(tmp_path: Path) -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/robots.txt":
            return httpx.Response(404)
        if request.url.path == "/old.xlsx":
            return httpx.Response(302, headers={"location": "/new.xlsx"})
        return httpx.Response(200, content=BODY)

    fetcher, _, _ = make(tmp_path, handler)
    entry = fetcher.fetch(f"{HOST}/old.xlsx", "f.xlsx", "SGMAI")
    assert entry.url == f"{HOST}/old.xlsx"
    assert (tmp_path / "raw" / "f.xlsx").read_bytes() == BODY


def test_a_redirect_to_another_host_is_refused(tmp_path: Path) -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/robots.txt":
            return httpx.Response(404)
        return httpx.Response(302, headers={"location": "https://example.org/f.xlsx"})

    fetcher, _, _ = make(tmp_path, handler)
    with pytest.raises(FetchError, match="allowlist"):
        fetcher.fetch(f"{HOST}/f.xlsx", "f.xlsx", "SGMAI")


def test_a_redirect_loop_is_stopped(tmp_path: Path) -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/robots.txt":
            return httpx.Response(404)
        return httpx.Response(302, headers={"location": "/again.xlsx"})

    fetcher, _, _ = make(tmp_path, handler)
    with pytest.raises(FetchError, match="redirects"):
        fetcher.fetch(f"{HOST}/f.xlsx", "f.xlsx", "SGMAI")


# ---------------------------------------------------------------- manifest


def entry(path: str = "a/b.xlsx") -> manifest.Entry:
    return manifest.Entry(
        path=path,
        url=f"{HOST}/{path}",
        fetched="2026-12-24",
        bytes=len(BODY),
        sha256=hashlib.sha256(BODY).hexdigest(),
        source="SGMAI",
    )


def test_manifest_round_trip_is_sorted_and_stable(tmp_path: Path) -> None:
    path = tmp_path / "manifest.yaml"
    entries = {e.path: e for e in (entry("z.xlsx"), entry("a.xlsx"))}
    manifest.save(path, entries)
    first = path.read_text()
    assert first.index("a.xlsx") < first.index("z.xlsx")
    assert manifest.load(path) == entries
    manifest.save(path, manifest.load(path))
    assert path.read_text() == first


def test_a_missing_manifest_is_empty(tmp_path: Path) -> None:
    assert manifest.load(tmp_path / "none.yaml") == {}


@pytest.mark.parametrize(
    "text",
    [
        "version: 2\nfiles: []\n",
        "- not a mapping\n",
        "version: 1\nfiles:\n  - path: a\n",
        (
            "version: 1\nfiles:\n"
            "  - {path: a, url: u, fetched: d, bytes: 1, sha256: s, source: x}\n"
            "  - {path: a, url: u, fetched: d, bytes: 1, sha256: s, source: x}\n"
        ),
    ],
)
def test_a_malformed_manifest_is_rejected(tmp_path: Path, text: str) -> None:
    path = tmp_path / "manifest.yaml"
    path.write_text(text)
    with pytest.raises(manifest.ManifestError):
        manifest.load(path)


def test_verify_detects_missing_and_altered_files(tmp_path: Path) -> None:
    item = entry("f.xlsx")
    with pytest.raises(manifest.ManifestError, match="missing"):
        manifest.verify(item, tmp_path)
    (tmp_path / "f.xlsx").write_bytes(BODY)
    manifest.verify(item, tmp_path)
    (tmp_path / "f.xlsx").write_bytes(BODY[::-1])
    with pytest.raises(manifest.ManifestError, match="sha256"):
        manifest.verify(item, tmp_path)
    (tmp_path / "f.xlsx").write_bytes(b"short")
    with pytest.raises(manifest.ManifestError, match="bytes"):
        manifest.verify(item, tmp_path)


def test_the_repository_manifest_is_valid() -> None:
    root = Path(__file__).resolve().parents[1]
    manifest.load(root / "data" / "manifest.yaml")


def test_a_network_error_becomes_a_fetch_error(tmp_path: Path) -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("no route", request=request)

    fetcher, _, _ = make(tmp_path, handler)
    with pytest.raises(FetchError, match="ConnectError"):
        fetcher.fetch(f"{HOST}/f.xlsx", "f.xlsx", "SGMAI")
