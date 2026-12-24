---
name: new-data-source
description: Checklist for adding a source of election data to the pipeline (a new site, file family or act). Use before writing a fetcher or parser for a source that is not yet in docs/sources.md.
---

# Adding a data source

Do the steps in order. Stop and report if one cannot be satisfied.

1. **Is it allowed?** The source is official (SGMAI, CNE, Diário da República, INE, DGT, regional
   official bodies) or open data with a stated licence. A community source is a last resort: it
   needs a gap with no official source, a licence, and `oficial = false` (ADR 0004). Media never.
2. **Terms and robots.** Read the site's reuse terms and `robots.txt`. Record both in
   `docs/sources.md`. If the terms must be accepted interactively, stop: that is the owner's call.
3. **Inventory before download.** Use the `fetch-explorer` agent to list files, sizes and formats.
   Estimate the total; anything that would take the project past its download cap needs the owner.
4. **Host allowlist.** Add the host to the fetch layer's allowlist with its rate limit.
5. **Fetch into `data/raw/<source>/`** and add each file to `data/manifest.yaml` (URL, date, bytes,
   sha256). Nothing under `data/raw/` is ever committed.
6. **Fixture.** Cut a small, representative sample (under 1 MB, no more personal data than needed)
   into `tests/fixtures/<source>/`. Include the awkward cases: islands, alphanumeric freguesia
   codes, coalitions, footnotes, empty rows.
7. **Parser** as a pure function with a test on the fixture. It checks the act date inside the file,
   keeps codes as text, and raises on a layout it does not recognise.
8. **Attribution.** Add the source to the `fonte` table with the wording required by ADR 0003.
9. **Docs.** Update `docs/sources.md` and the affected cells of `docs/coverage.md`.
10. **Check.** `uv run just check`, then the `security-reviewer` agent if the fetcher or an archive
    extractor changed.
