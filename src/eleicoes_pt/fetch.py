"""Polite, restricted HTTP fetching of official source files.

Everything fetched is untrusted input. The fetcher therefore

* only talks HTTPS to hosts on an explicit allowlist, redirects included;
* identifies itself honestly and obeys ``robots.txt`` and its crawl delay;
* waits between requests to the same host;
* caps the size of every download and records its SHA-256;
* fails loudly: a network or HTTP error is never turned into a missing file.

A source published as a tree of small pages is fetched page by page, from its
first page, and kept as one archive with one manifest entry (ADR 0012).

The network is isolated behind ``httpx.Client``, so tests inject a mock
transport and a fake clock.
"""

from __future__ import annotations

import hashlib
import os
import re
import shutil
import time
import urllib.robotparser
import zipfile
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path
from urllib.parse import urljoin, urlsplit

import httpx

from eleicoes_pt import __version__
from eleicoes_pt.manifest import Entry, sha256_of

USER_AGENT = f"eleicoes-pt/{__version__} (+https://github.com/nunoz/eleicoes-pt)"

# Host -> minimum seconds between requests. A host absent from this table is
# refused. `robots.txt` may raise the delay, never lower it.
ALLOWED_HOSTS: dict[str, float] = {
    "www.sg.mai.gov.pt": 2.0,
    "www.eleicoes.mai.gov.pt": 1.0,
    "www.cne.pt": 10.0,
    "smi.ine.pt": 2.0,
    "www.dgterritorio.gov.pt": 2.0,
    "geo2.dgterritorio.gov.pt": 2.0,
}

DEFAULT_MAX_BYTES = 150_000_000
MAX_REDIRECTS = 5
MAX_PAGE_BYTES = 500_000
MAX_TREE_BYTES = 200_000_000  # of all the pages of one tree, before they are packed
PAGES_FOLDER = ".paginas"  # beside the archive, while its pages are being fetched
_PAGE = re.compile(r"[A-Za-z0-9][A-Za-z0-9_-]*\.html")
# What a page leads to: its name and bytes in, the names of other pages out.
Seguir = Callable[[str, bytes], Sequence[str]]
_CHUNK = 1 << 16


class FetchError(RuntimeError):
    """A download was refused or failed."""


@dataclass
class Fetcher:
    """Downloads files from allowlisted hosts into the raw data directory."""

    client: httpx.Client
    raw_root: Path
    sleep: Callable[[float], None] = time.sleep
    clock: Callable[[], float] = time.monotonic
    today: Callable[[], date] = date.today
    _last_request: dict[str, float] = field(default_factory=dict)
    _robots: dict[str, urllib.robotparser.RobotFileParser | None] = field(default_factory=dict)

    @classmethod
    def create(cls, raw_root: Path) -> Fetcher:
        """Return a fetcher with the project's default HTTP settings."""
        client = httpx.Client(
            headers={"User-Agent": USER_AGENT, "Accept": "*/*"},
            timeout=httpx.Timeout(60.0, connect=20.0),
            follow_redirects=False,  # redirects are followed by hand, host by host
        )
        return cls(client=client, raw_root=raw_root)

    # ------------------------------------------------------------ policy

    @staticmethod
    def _host_of(url: str) -> str:
        parts = urlsplit(url)
        if parts.scheme != "https":
            raise FetchError(f"{url}: only https is allowed")
        host = parts.hostname or ""
        if host not in ALLOWED_HOSTS:
            raise FetchError(f"{url}: host {host!r} is not on the allowlist")
        if parts.username or parts.password:
            raise FetchError(f"{url}: credentials in a URL are not allowed")
        return host

    def _robots_for(self, host: str) -> urllib.robotparser.RobotFileParser | None:
        """Return the parsed robots.txt of a host, or None if it has none."""
        if host not in self._robots:
            self._wait(host)
            response = self.client.get(f"https://{host}/robots.txt")
            if response.status_code == httpx.codes.OK:
                parser = urllib.robotparser.RobotFileParser()
                parser.parse(response.text.splitlines())
                self._robots[host] = parser
            elif response.status_code in (httpx.codes.NOT_FOUND, httpx.codes.GONE):
                self._robots[host] = None
            else:
                raise FetchError(
                    f"https://{host}/robots.txt: HTTP {response.status_code}; "
                    "refusing to fetch without knowing the rules"
                )
        return self._robots[host]

    def _delay_for(self, host: str) -> float:
        delay = ALLOWED_HOSTS[host]
        robots = self._robots.get(host)
        if robots is not None:
            crawl_delay = robots.crawl_delay(USER_AGENT)
            if crawl_delay is not None:
                delay = max(delay, float(crawl_delay))
        return delay

    def _wait(self, host: str) -> None:
        """Sleep until the per-host delay since the previous request has passed."""
        last = self._last_request.get(host)
        if last is not None:
            remaining = self._delay_for(host) - (self.clock() - last)
            if remaining > 0:
                self.sleep(remaining)
        self._last_request[host] = self.clock()

    def _check_allowed(self, url: str) -> str:
        host = self._host_of(url)
        robots = self._robots_for(host)
        if robots is not None and not robots.can_fetch(USER_AGENT, url):
            raise FetchError(f"{url}: disallowed by robots.txt")
        return host

    # ---------------------------------------------------------- download

    def _destination(self, relative: str) -> Path:
        """Resolve a manifest path inside the raw root, refusing escapes."""
        root = self.raw_root.resolve()
        target = (root / relative).resolve()
        if not target.is_relative_to(root) or target == root:
            raise FetchError(f"{relative}: destination escapes the raw data directory")
        return target

    def fetch(
        self,
        url: str,
        relative: str,
        source: str,
        *,
        known: Entry | None = None,
        max_bytes: int = DEFAULT_MAX_BYTES,
    ) -> Entry:
        """Download ``url`` to ``raw_root/relative`` and return its manifest entry.

        If ``known`` describes a file already on disk with the same URL, size and
        checksum, nothing is requested and ``known`` is returned unchanged.
        """
        try:
            return self._fetch(url, relative, source, known, max_bytes)
        except httpx.HTTPError as error:
            raise FetchError(f"{url}: {type(error).__name__}: {error}") from error

    def _fetch(
        self,
        url: str,
        relative: str,
        source: str,
        known: Entry | None,
        max_bytes: int,
        *,
        redirects: bool = True,
    ) -> Entry:
        target = self._destination(relative)
        if (
            known is not None
            and known.url == url
            and target.is_file()
            and target.stat().st_size == known.bytes
            and sha256_of(target) == known.sha256
        ):
            return known

        current = url
        for _ in range(MAX_REDIRECTS + 1):
            host = self._check_allowed(current)
            self._wait(host)
            with self.client.stream("GET", current) as response:
                if response.is_redirect:
                    location = response.headers.get("location")
                    if not redirects:
                        raise FetchError(f"{current}: unexpected redirect")
                    if not location:
                        raise FetchError(f"{current}: redirect without a location")
                    current = urljoin(current, location)
                    continue
                if response.status_code != httpx.codes.OK:
                    raise FetchError(f"{current}: HTTP {response.status_code}")
                declared = response.headers.get("content-length")
                if declared is not None and declared.isdigit() and int(declared) > max_bytes:
                    raise FetchError(f"{current}: {declared} bytes exceeds the {max_bytes} limit")
                size, digest = self._save(response, target, max_bytes, current)
            return Entry(
                path=relative,
                url=url,
                fetched=self.today().isoformat(),
                bytes=size,
                sha256=digest,
                source=source,
            )
        raise FetchError(f"{url}: more than {MAX_REDIRECTS} redirects")

    def crawl(
        self,
        url: str,
        relative: str,
        source: str,
        seguir: Seguir,
        *,
        max_pages: int,
        known: Entry | None = None,
        max_bytes: int = DEFAULT_MAX_BYTES,
    ) -> Entry:
        """Download the tree of pages that starts at ``url`` into one archive.

        Every page lives in the folder of ``url``; ``seguir`` reads a page and
        names the pages it leads to. Until the whole tree is there the pages
        are kept in a folder beside the archive, so that a fetch that failed
        goes on from where it stopped; the archive is written last and the
        folder is then removed. One page that cannot be fetched fails the fetch,
        a page is never taken from a redirect, and a page ``seguir`` refuses is
        not kept for the next attempt.
        """
        target = self._destination(relative)
        if (
            known is not None
            and known.url == url
            and target.is_file()
            and target.stat().st_size == known.bytes
            and sha256_of(target) == known.sha256
        ):
            return known
        base, _, first = url.rpartition("/")
        folder = relative + PAGES_FOLDER
        if (self.raw_root / folder).is_symlink():
            raise FetchError(f"{folder}: the folder of the pages is a symbolic link")
        queue, seen, total = [first], {first}, 0
        try:
            for name in queue:  # grows while it is walked
                size, leads_to = self._page(base, folder, name, source, seguir)
                total += size
                if total > MAX_TREE_BYTES:
                    raise FetchError(f"{url}: the pages exceed the {MAX_TREE_BYTES} byte limit")
                for found in leads_to:
                    if found not in seen:
                        seen.add(found)
                        queue.append(found)
                if len(queue) > max_pages:
                    raise FetchError(f"{url}: more than {max_pages} pages")
        except httpx.HTTPError as error:
            raise FetchError(f"{url}: {type(error).__name__}: {error}") from error
        size = self._pack(target, self._destination(folder), sorted(queue), max_bytes, url)
        shutil.rmtree(self._destination(folder))
        return Entry(
            path=relative,
            url=url,
            fetched=self.today().isoformat(),
            bytes=size,
            sha256=sha256_of(target),
            source=source,
        )

    def _page(
        self, base: str, folder: str, name: str, source: str, seguir: Seguir
    ) -> tuple[int, Sequence[str]]:
        """Fetch one page of a tree unless it is there; return its size and where it leads."""
        if not _PAGE.fullmatch(name):
            raise FetchError(f"{base}/: unexpected page name {name[:60]!r}")
        relative = f"{folder}/{name}"
        page = self._destination(relative)
        if page.is_file() and page.stat().st_size > MAX_PAGE_BYTES:
            page.unlink()  # not a page this class saved: it is asked for again
        if not page.is_file():
            self._fetch(f"{base}/{name}", relative, source, None, MAX_PAGE_BYTES, redirects=False)
        content = page.read_bytes()
        try:
            return len(content), seguir(name, content)
        except Exception:
            page.unlink(missing_ok=True)
            raise

    @staticmethod
    def _pack(target: Path, folder: Path, names: Sequence[str], max_bytes: int, url: str) -> int:
        """Write the pages to one archive, the same bytes for the same pages."""
        partial = target.with_name(target.name + ".part")
        try:
            with zipfile.ZipFile(partial, "w", zipfile.ZIP_DEFLATED) as archive:
                for name in names:
                    info = zipfile.ZipInfo(name, date_time=(1980, 1, 1, 0, 0, 0))
                    info.compress_type = zipfile.ZIP_DEFLATED
                    info.external_attr = 0o644 << 16
                    archive.writestr(info, (folder / name).read_bytes())
            size = partial.stat().st_size
            if size > max_bytes:
                raise FetchError(f"{url}: the archive exceeds the {max_bytes} byte limit")
            os.replace(partial, target)
        finally:
            partial.unlink(missing_ok=True)
        return size

    @staticmethod
    def _save(response: httpx.Response, target: Path, max_bytes: int, url: str) -> tuple[int, str]:
        """Stream a response to ``target`` atomically; return its size and SHA-256."""
        target.parent.mkdir(parents=True, exist_ok=True)
        partial = target.with_name(target.name + ".part")
        digest = hashlib.sha256()
        size = 0
        try:
            with partial.open("wb") as handle:
                for chunk in response.iter_bytes(_CHUNK):
                    size += len(chunk)
                    if size > max_bytes:
                        raise FetchError(f"{url}: body exceeds the {max_bytes} byte limit")
                    digest.update(chunk)
                    handle.write(chunk)
            if size == 0:
                raise FetchError(f"{url}: empty body")
            os.replace(partial, target)
        finally:
            partial.unlink(missing_ok=True)
        return size, digest.hexdigest()
