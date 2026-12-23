"""Local evidence checks and an explicitly requested DOI metadata lookup."""
from datetime import date, datetime, timezone
import json
from decimal import Decimal
from hashlib import sha256
from pathlib import Path
import re
from crop_quality import assess_crop
from display_labels import unique_labels
from panel_coverage import panel_gaps
import visual_evidence as visual
from urllib.parse import quote, unquote, urlparse

# Caption candidates, not an assertion that a float actually appears on the page.
CAPTION = re.compile(
    r"^\s*(?:(?P<prefix>extended\s+data|supplementary|supplemental|appendix|online|si)\s+)?"
    r"(?P<kind>fig(?:ure)?|tab(?:le)?|alg(?:orithm)?|scheme|chart|listing|box|exhibit|plate|panel|"
    r"الشكل|الجدول|图|表|図)\.?\s+"
    r"(?P<number>(?:[a-z]\.?)?\d+(?:[.-]\d+)*[a-z]?|[ivxlcdm]+)(?=[\s.:)–—-]|$)",
    re.IGNORECASE | re.MULTILINE,
)
_MENTION_TAIL = re.compile(
    r"^(?:shows?|illustrates?|presents?|depicts?|summari[sz]es?|"
    r"compares?|plots?|is|are|was|were|contains?|lists?|displays?)\b",
    re.IGNORECASE,
)
_KIND_NAMES = {
    "fig": "Figure", "figure": "Figure", "tab": "Table", "table": "Table",
    "alg": "Algorithm", "algorithm": "Algorithm", "scheme": "Scheme",
    "chart": "Chart", "listing": "Listing", "box": "Box", "exhibit": "Exhibit",
    "plate": "Plate", "panel": "Panel", "الشكل": "Figure", "الجدول": "Table",
    "图": "Figure", "表": "Table", "図": "Figure",
}


def caption_label(line):
    """Return a normalized caption label from a caption-like line, else None."""
    if not isinstance(line, str):
        return None
    match = CAPTION.search(line)
    if not match:
        return None
    rest = line[match.end():]
    if rest and not rest[0].isspace():
        if rest[0] not in ".:)–—-":
            return None
    elif rest.strip():
        tail = rest.lstrip()
        if tail.startswith("(") or _MENTION_TAIL.match(tail):
            return None
    raw_kind = match["kind"].lower()
    kind = _KIND_NAMES.get(raw_kind, _KIND_NAMES.get(raw_kind.rstrip("."), raw_kind.title()))
    prefix = match["prefix"]
    if prefix:
        prefix = "Extended Data" if prefix.casefold().startswith("extended") else (
            "Supplementary" if prefix.casefold().startswith("supplement") else prefix.strip().title()
        )
        kind = prefix + " " + kind
    number = "".join(str(int(c)) if c.isdecimal() else c for c in match["number"])
    return f"{kind} {number.upper()}"


def candidates(text):
    labels = []
    for line in text.splitlines():
        label = caption_label(line)
        if label:
            labels.append(label)
    return {name: {"status": "pending"} for name in unique_labels(labels)}

def add_commands(sub):
    p = sub.add_parser("locate", help="Rank possible supporting or counterevidence without recording coverage")
    p.add_argument("query")
    p.add_argument("--limit", type=int, default=5)
    p = sub.add_parser("panel_read", help="Commit a panel observation before the prose comparison")
    p.add_argument("--recheck", help="Explain prior exposure when reopening an already compared display")
    p.add_argument("page", type=int)
    p.add_argument("label")
    for key in ("panel", "axes", "legend", "denominator", "unit", "uncertainty", "readout", "run"):
        p.add_argument("--" + key, required=True)
    p = sub.add_parser("display", help="Check a named figure or table against its caption and text")
    p.add_argument("page", type=int)
    p.add_argument("label")
    p.add_argument("--box", type=int, nargs=4, metavar=("LEFT", "TOP", "RIGHT", "BOTTOM"),
                   help="Pixel coordinates in the full rendered PNG")
    p.add_argument("--claim-line", type=int)
    p.add_argument("--claim-quote")
    p.add_argument("--expect-panel", action="append", help="Repeat for every required panel read")
    p.add_argument("--crop-review", help="Explain why the flagged crop is complete")
    p.add_argument("--add", action="store_true", help="Register a label missed by extraction")
    p.add_argument("--status", required=True, choices=["match", "conflict", "unclear", "mention"])
    p.add_argument("--finding", required=True)


def crop(path, box, flags=None, layout=None):
    """Extract pixels from a previously hash-checked page without changing it."""
    import pymupdf
    page = pymupdf.Pixmap(str(path))
    x0, y0, x1, y1 = box
    if not (0 <= x0 < x1 <= page.width and 0 <= y0 < y1 <= page.height):
        raise ValueError(f"Box outside page bounds of {page.width} by {page.height} pixels")
    if flags is not None:
        if layout:
            sx = page.width / float(layout["width"])
            sy = page.height / float(layout["height"])
            def scale_rect(rect):
                return [rect[0] * sx, rect[1] * sy, rect[2] * sx, rect[3] * sy]
            prose = [scale_rect(rect) for rect in layout.get("prose_rects", [])]
            band = layout.get("band_width")
            flags.extend(assess_crop(
                box, page.width, page.height,
                prose_rects=prose,
                band_width=(band * sx if band is not None else None),
                had_graphics=layout.get("had_graphics"),
            ))
        else:
            flags.extend(assess_crop(box, page.width, page.height))
    panel = pymupdf.Pixmap(page.colorspace, pymupdf.IRect(*box), 0)
    panel.copy(page, panel.irect)
    return panel.tobytes("png")


def record_display(audit, args, claim=None, panel=None, flags=None):
    key = str(args.page)
    label = args.label.strip()
    targets = audit.setdefault("displays", {}).setdefault(key, {})
    if not label or not args.finding.strip():
        raise ValueError("Supply a label and specific finding")
    if label not in targets and not args.add:
        raise ValueError("Unknown display. Check the label or use --add for an unlisted display.")
    row = dict(targets.get(label, {}), status=args.status, finding=args.finding.strip())
    if args.expect_panel:
        expected = [v.strip() for v in args.expect_panel]
        panel_gaps(expected, [])
        if panel_gaps(row.get("expected_panels", []), expected):
            raise ValueError("Retain all previously expected panels")
        row["expected_panels"] = expected
    if args.box:
        checksum = sha256(panel).hexdigest()
        if row.get("box") != args.box or row.get("crop_sha256") != checksum:
            row.pop("crop_review", None)
        row.update(box=args.box, claim=claim, crop_sha256=checksum, crop_flags=flags)
    if args.crop_review is not None:
        if not row.get("crop_flags") or not args.crop_review.strip():
            raise ValueError("Supply a reason for a flagged crop only")
        row["crop_review"] = args.crop_review.strip()
    if targets.get(label) != row:
        targets[label] = row
        visual.invalidate(audit, key)
    return row


def display_issues(audit, page):
    for label, row in audit.get("displays", {}).get(page, {}).items():
        missing = visual.gaps(audit, page, label, row)
        if missing:
            yield f"Record {len(missing)} missing panel reads for {label} on page {page}"
        if row.get("crop_flags") and not row.get("crop_review"):
            yield f"Inspect {label} on page {page} and correct the box or explain with --crop-review"
        if row["status"] not in ("match", "conflict", "mention"):
            yield f"Check {label} on page {page}"
        if row["status"] == "conflict" and audit["visuals"].get(page, {}).get("status") != "issue":
            yield f"Record the {label} conflict in visual {page} --status issue"


def literature_options(p):
    lookup = p.add_mutually_exclusive_group()
    lookup.add_argument("--crossref", action="store_true", help="Send only this public DOI to Crossref")
    lookup.add_argument("--crossref-file", type=Path, help="Saved Crossref works JSON for offline checking")
    lookup.add_argument("--datacite-file", type=Path, help="Saved DataCite JSON for offline checking")
    identity = p.add_mutually_exclusive_group()
    identity.add_argument("--arxiv", help="Versioned arXiv identifier, e.g. 2401.12345v2")
    identity.add_argument("--doi", help="DOI visible in the local article")
    p.add_argument("--unavailable", choices=("source", "edition", "passage"),
                   help="Classify a limitation without creating a citation receipt")
    p.add_argument("--authors", help="Ordered, comma-separated cited family names to compare with Crossref")
    p.add_argument("--volume", help="Cited journal volume")
    p.add_argument("--issue", help="Cited journal issue")
    p.add_argument("--pages", help="Cited page range")
    p.add_argument("--article-number", help="Cited article number")
    p.add_argument("--journal", help="Cited journal or container title")
    p.add_argument("--version", help="Edition or version actually inspected")
    p.add_argument("--retrieved", type=date.fromisoformat)
    p.add_argument("--source-file", type=Path, help="Local primary PDF or UTF-8 text for passage matching")
    p.add_argument("--published", type=date.fromisoformat, help="First public date of cited version (YYYY-MM-DD)")
    p.add_argument("--as-of", type=date.fromisoformat, help="Manuscript cutoff (YYYY-MM-DD)")
    p.add_argument("--relation", choices=["supports", "contradicts", "context", "uncertain"])
    p.add_argument("--standing", choices=["current", "corrected", "retracted", "concern", "unknown"])


def normalized(text):
    return " ".join(text.split())


def match_passage(path, passage, audit):
    raw = path.read_bytes()
    digest = sha256(raw).hexdigest()
    if digest in (audit.get("source"), audit.get("pdf")):
        raise ValueError("Compare against an external source, not this manuscript")
    if path.suffix.lower() == ".pdf":
        from pdf_guard import parse
        positions = [f"page {i}" for i, text in enumerate(parse(raw), 1)
                     if normalized(passage) in normalized(text)]
    else:
        text = raw.decode("utf-8")
        # Retain the line on which a potentially wrapped quotation starts.
        tokens = re.split(r"\s+", passage.strip())
        pattern = r"\s+".join(re.escape(token) for token in tokens)
        positions = [f"line {text.count(chr(10), 0, m.start()) + 1}" for m in re.finditer(pattern, text)]
    if not positions:
        raise ValueError("Passage not found in the supplied source. Check the version and exact wording.")
    return {"sha256": digest, "locations": positions}


def doi_key(value):
    return re.sub(r"^(?:https?://(?:dx[.])?doi[.]org/|doi:\s*)", "", value.strip().casefold())


def author_key(value):
    from citation_fields import _normalize_text
    return _normalize_text(value) or ""


def citation_inventory(audit):
    """Group repeated source identities by edition. Reuse across claims is normal."""
    groups, unresolved, limitations = {}, [], []
    for claim, rows in audit["literature"].items():
        for index, row in enumerate(rows, 1):
            if row.get("superseded"):
                continue
            identifier = row.get("arxiv") or row.get("doi")
            if not identifier:
                unresolved.append([claim, index])
                limitations.append(dict(claim=claim, entry=index, reason=row.get("unavailable", "unverified")))
                continue
            key = (identifier, row.get("version"))
            groups.setdefault(key, []).append(dict(claim=claim, entry=index,
                authors=row.get("author_match", "unchecked"), standing=row.get("standing"),
                relation=row.get("relation"), eligible=eligible(row),
                retrieved=row.get("retrieved"), published=row.get("published")))
    return dict(editions=[dict(identifier=i, version=v, entries=group, repeated=len(group)>1)
                          for (i, v), group in groups.items()], unresolved=unresolved, limitations=limitations)


def receipt(args):
    url = urlparse(args.url)
    if args.arxiv:
        identifier = args.arxiv.strip()
        match = re.fullmatch(r"((?:[0-9]{2}(?:0[1-9]|1[0-2])\.[0-9]{4,5}|[a-zA-Z.-]+/[0-9]{7}))(v[1-9][0-9]*)", identifier)
        if not match or (args.version and args.version.strip() != match[2]):
            raise ValueError("Supply a versioned arXiv ID matching the inspected version")
        if (url.hostname not in ("arxiv.org", "www.arxiv.org", "export.arxiv.org")
                or unquote(url.path).removesuffix(".pdf") not in ("/abs/"+identifier, "/pdf/"+identifier)):
            raise ValueError("Use the matching versioned arXiv URL")
    else:
        doi = doi_key(args.doi)
        if not re.fullmatch(r"10\.\d{4,9}/\S+", doi) or not args.version.strip():
            raise ValueError("Supply a DOI and nonempty version")
        if url.hostname in ("doi.org", "dx.doi.org") and unquote(url.path[1:]).lower() != doi:
            raise ValueError("DOI and resolver URL disagree")
    if args.retrieved > date.today():
        raise ValueError("Retrieval cannot be in the future")
    if args.retrieved < args.published:
        raise ValueError("The retrieval date precedes the cited version")
    path = args.source_file.resolve()
    if path.suffix.lower() == ".pdf":
        from pdf_guard import parse
        header = parse(path.read_bytes())[0]
    else:
        header = path.read_text(encoding="utf-8")[:4096]
    if args.arxiv:
        versions = re.findall(r"(?i)\barxiv\s*:\s*" + re.escape(match[1]) + r"(v[0-9]+)\b", header)
        if match[2] not in versions:
            raise ValueError("Versioned arXiv ID absent from article header")
        if len(set(versions)) != 1:
            raise ValueError("Conflicting arXiv versions in header. Verify the cited edition")
        return dict(arxiv=identifier, version=match[2], retrieved=args.retrieved.isoformat(),
                    source_path=str(path)), header
    if not re.search(r"(?<![\w.])" + re.escape(doi) + r"(?=$|\s|[.,;)\]](?:\s|$))", header, re.I):
        raise ValueError("DOI absent from article header. Inspect the cited file.")
    return dict(doi=doi, version=args.version.strip(), retrieved=args.retrieved.isoformat(),
                source_path=str(path)), header


def urlopen(*args, **kwargs):
    from urllib.request import urlopen as open_url
    return open_url(*args, **kwargs)


PROVIDER_STATES = ("resolved", "absent", "unknown", "invalid")
NON_CITABLE_TYPES = {"peer-review", "peer_review", "component", "decision-letter"}
NON_CITABLE_TITLE = re.compile(
    r"^\s*(?:review for|decision letter for|author response|corrigendum|erratum|"
    r"retraction|expression of concern|reply to|comment on)\b",
    re.IGNORECASE,
)


def provider_receipt(provider, status, query, *, url=None, sha256=None,
                     checked_at=None, reason=None, agency=None):
    """Build a per-provider identity receipt. Unknown is never absence."""
    if not isinstance(provider, str) or not provider.strip():
        raise ValueError("Supply a provider name")
    if status not in PROVIDER_STATES:
        raise ValueError("Unknown provider state")
    if not isinstance(query, str) or not query.strip():
        raise ValueError("Supply a provider query")
    receipt = dict(
        provider=provider.strip(), status=status, query=query.strip(),
        checked_at=checked_at or datetime.now(timezone.utc).isoformat(),
    )
    for key, value in (("url", url), ("sha256", sha256), ("reason", reason), ("agency", agency)):
        if value is not None:
            receipt[key] = value
    return receipt


def combine_provider_states(receipts):
    """Combine independent provider receipts without turning failures into absence."""
    if not isinstance(receipts, list) or not receipts:
        raise ValueError("Supply at least one provider receipt")
    states = []
    for row in receipts:
        if not isinstance(row, dict) or row.get("status") not in PROVIDER_STATES:
            raise ValueError("Invalid provider receipt")
        states.append(row["status"])
    if "resolved" in states:
        return "resolved"
    if "unknown" in states:
        return "unknown"
    if "invalid" in states:
        return "invalid"
    return "absent" if all(state == "absent" for state in states) else "unknown"


def _non_citable(record_type, title):
    kind = str(record_type or "").strip().casefold()
    if kind in NON_CITABLE_TYPES:
        return f"registry type {kind} is not citable support"
    if isinstance(title, str) and NON_CITABLE_TITLE.search(title):
        return "registry title marks a review-artifact/notice rather than a citable work"
    return None


def _crossref_record(doi, payload, raw, *, url, origin):
    msg = payload.get("message") if isinstance(payload, dict) else None
    from citation_fields import compare_reference
    if not isinstance(msg, dict) or compare_reference({"doi": doi}, {"DOI": msg.get("DOI")})["doi"] != "matched":
        raise ValueError("Crossref DOI mismatch. Check the record.")
    titles = msg.get("title")
    if not isinstance(titles, list) or not titles or not isinstance(titles[0], str) or not titles[0].strip():
        raise ValueError("Missing Crossref title")
    updates = msg.get("updated-by", [])
    if not isinstance(updates, list) or not all(isinstance(u, dict) for u in updates):
        raise ValueError("Malformed Crossref updates")
    notices = [dict(kind=str(u.get("type", "unknown")).lower(), doi=str(u.get("DOI", "")))
               for u in updates]
    author_rows = msg.get("author", [])
    families = []
    if isinstance(author_rows, list) and all(isinstance(a, dict) for a in author_rows):
        families = [author_key(a["family"]) for a in author_rows
                    if isinstance(a.get("family"), str) and a["family"].strip()]
        if len(families) != len(author_rows):
            families = []
    record_type = msg.get("type") if isinstance(msg.get("type"), str) else None
    reason = _non_citable(record_type, titles[0])
    pages = msg.get("page") if msg.get("page") is not None else msg.get("pages")
    fields = dict(
        volume=msg.get("volume"),
        issue=msg.get("issue"),
        pages=pages,
        article_number=msg.get("article-number", msg.get("article_number")),
        journal=msg.get("container-title", msg.get("journal")),
    )
    published = msg.get("published") or msg.get("published-print") or msg.get("published-online")
    return dict(title=titles[0], families=families, notices=notices, published=published, url=url,
                origin=origin, provider="crossref", agency="Crossref",
                sha256=sha256(raw).hexdigest(),
                checked=datetime.now(timezone.utc).isoformat(), type=record_type,
                citable=reason is None, non_citable_reason=reason, fields=fields)


def _datacite_families(creators):
    families = []
    if not isinstance(creators, list):
        return families
    for creator in creators:
        if not isinstance(creator, dict):
            return []
        family = creator.get("familyName")
        if not isinstance(family, str) or not family.strip():
            name = creator.get("name")
            if not isinstance(name, str) or not name.strip():
                return []
            family = name.split(",", 1)[0] if "," in name else name.split()[-1]
        families.append(author_key(family))
    return families


def _datacite_record(doi, payload, raw, *, url, origin):
    from citation_fields import compare_reference
    if not isinstance(payload, dict):
        raise ValueError("Invalid DataCite record")
    data = payload.get("data") if isinstance(payload.get("data"), dict) else payload
    attrs = data.get("attributes") if isinstance(data.get("attributes"), dict) else data
    if not isinstance(attrs, dict):
        raise ValueError("Invalid DataCite record")
    observed_doi = attrs.get("doi") or (data.get("id") if isinstance(data, dict) else None) or payload.get("doi") or payload.get("DOI")
    if not observed_doi or compare_reference({"doi": doi}, {"doi": observed_doi})["doi"] != "matched":
        raise ValueError("DataCite DOI mismatch. Check the record.")
    titles = attrs.get("titles")
    title = None
    if isinstance(titles, list):
        for entry in titles:
            if isinstance(entry, str) and entry.strip():
                title = entry.strip()
                break
            if isinstance(entry, dict) and isinstance(entry.get("title"), str) and entry["title"].strip():
                title = entry["title"].strip()
                break
    elif isinstance(attrs.get("title"), str) and attrs["title"].strip():
        title = attrs["title"].strip()
    if not title:
        raise ValueError("Missing DataCite title")
    families = _datacite_families(attrs.get("creators"))
    year = attrs.get("publicationYear", attrs.get("year"))
    try:
        year = int(year) if year is not None and not isinstance(year, bool) else None
    except (TypeError, ValueError):
        year = None
    container = attrs.get("container") if isinstance(attrs.get("container"), dict) else {}
    pages = None
    if container.get("firstPage") or container.get("lastPage"):
        pages = f"{container.get('firstPage', '')}-{container.get('lastPage', '')}".strip("-")
    else:
        pages = attrs.get("pages") or attrs.get("page")
    fields = dict(
        volume=attrs.get("volume", container.get("volume")),
        issue=attrs.get("issue", container.get("issue")),
        pages=pages,
        article_number=attrs.get("articleNumber", attrs.get("article_number")),
        journal=((container.get("title") if isinstance(container, dict) else None)
                 or attrs.get("container-title") or attrs.get("journal") or attrs.get("publisher")),
    )
    types = attrs.get("types") if isinstance(attrs.get("types"), dict) else {}
    record_type = types.get("resourceTypeGeneral") or attrs.get("type")
    reason = _non_citable(record_type, title)
    notices = []
    return dict(title=title, families=families, notices=notices,
                published={"date-parts": [[year]]} if year else None, year=year,
                url=url, origin=origin, provider="datacite", agency="DataCite",
                sha256=sha256(raw).hexdigest(),
                checked=datetime.now(timezone.utc).isoformat(), type=record_type,
                citable=reason is None, non_citable_reason=reason, fields=fields)


def registry_record(doi, path, provider=None):
    """Read a single public works record. No manuscript text in the request."""
    limit = 4 * 1024 * 1024
    if path is not None:
        with Path(path).open("rb") as source:
            raw = source.read(limit + 1)
    else:
        if provider == "datacite":
            url = "https://api.datacite.org/dois/" + quote(doi, safe="")
        else:
            url = "https://api.crossref.org/works/" + quote(doi, safe="")
        from urllib.request import Request
        req = Request(url, headers={"User-Agent": "Veridex/1.0", "Accept": "application/json"})
        with urlopen(req, timeout=15) as response:
            raw = response.read(limit + 1)
    if len(raw) > limit:
        raise ValueError("Registry record exceeds 4 MiB")
    payload = json.loads(raw)
    if provider is None:
        provider = "datacite" if isinstance(payload, dict) and isinstance(payload.get("data"), dict) else "crossref"
    if provider == "datacite":
        url = "https://api.datacite.org/dois/" + quote(doi, safe="")
        return _datacite_record(doi, payload, raw, url=url,
                                origin="file" if path is not None else "live")
    if provider != "crossref":
        raise ValueError("Unsupported registry provider")
    url = "https://api.crossref.org/works/" + quote(doi, safe="")
    return _crossref_record(doi, payload, raw, url=url,
                            origin="file" if path is not None else "live")


def resolve_registry(doi, *, provider="crossref", path=None, fetcher=None):
    """Resolve one provider record and return (record|None, receipt)."""
    from urllib.error import HTTPError, URLError
    try:
        if fetcher is not None:
            record = fetcher(provider, doi)
        else:
            record = registry_record(doi, path, provider)
        if not isinstance(record, dict):
            raise ValueError("Malformed registry record")
        return record, provider_receipt(
            record.get("provider", provider), "resolved", doi,
            url=record.get("url"), sha256=record.get("sha256"),
            checked_at=record.get("checked"), agency=record.get("agency"),
        )
    except HTTPError as exc:
        status = "absent" if exc.code == 404 else "unknown"
        return None, provider_receipt(provider, status, doi, reason=f"HTTP {exc.code}")
    except (URLError, TimeoutError, OSError) as exc:
        return None, provider_receipt(provider, "unknown", doi, reason=type(exc).__name__)
    except (json.JSONDecodeError, ValueError, TypeError) as exc:
        return None, provider_receipt(provider, "invalid", doi, reason=str(exc)[:160])


def _registry_year(record):
    if isinstance(record.get("year"), int):
        return record["year"]
    published = record.get("published")
    parts = published.get("date-parts") if isinstance(published, dict) else None
    if isinstance(parts, list) and parts and isinstance(parts[0], list) and parts[0]:
        try:
            return int(parts[0][0])
        except (TypeError, ValueError):
            return None
    return None

def record_work(audit, args):
    rows = audit["literature"].setdefault(args.claim, [])
    row = dict(url=args.url, query=args.query, passage=args.passage, comparison=args.comparison.strip())
    if not row["comparison"]:
        raise ValueError("A substantive comparison or limitation is required")
    crossref_file = getattr(args, "crossref_file", None)
    datacite_file = getattr(args, "datacite_file", None)
    if crossref_file and datacite_file:
        raise ValueError("Choose one saved registry record")
    lookup = bool(getattr(args, "crossref", False) or crossref_file or datacite_file)
    fields = (args.source_file, args.published, args.as_of, args.relation, args.standing)
    if args.unavailable:
        if any((args.url,args.query,args.passage,args.arxiv,args.doi,args.version,args.retrieved,
                args.authors, lookup, *fields)):
            raise ValueError("Record an unavailable source, edition or passage as a limitation alone")
        row["unavailable"] = args.unavailable
    if args.authors is not None and not lookup:
        raise ValueError("Author comparison requires Crossref metadata")
    if lookup and not args.doi:
        raise ValueError("Crossref lookup requires --doi and a complete local receipt")
    provenance = (args.doi or args.arxiv, args.version or args.arxiv, args.retrieved)
    if any(v is not None for v in provenance) and not (all(provenance) and all(fields)):
        raise ValueError("Supply --doi, --version and --retrieved (or versioned --arxiv and --retrieved) with a complete local citation")
    local = bool(audit.get("confidential") and args.source_file and not args.url)
    if local and (lookup or args.doi or args.arxiv):
        raise ValueError("Use a local passage without registry lookup in confidential mode")
    if args.url or local:
        if not local and (audit.get("confidential") or not audit["allow_search"]):
            raise ValueError("External search disabled for this session")
        url = urlparse(args.url)
        if not local and (url.scheme not in ("https", "http") or not url.hostname):
            raise ValueError("Use a primary source URL")
        if not (args.query or "").strip() or not (args.passage or "").strip():
            raise ValueError("Provide the retrieval query and a primary-source passage")
        if any(fields):
            if not all(fields):
                raise ValueError("Supply --source-file, --published, --as-of, --relation and --standing together")
            cutoff = args.as_of.isoformat()
            if audit.get("cutoff", cutoff) != cutoff:
                raise ValueError("Use the same manuscript cutoff across the session")
            row.update(match_passage(args.source_file, args.passage, audit))
            row["author_match"] = "not_requested"
            # Persist the passage source for both URL and local receipts.  Audit
            # revalidates this path so later edits cannot silently invalidate
            # an eligible source receipt.
            row["source_path"] = str(Path(args.source_file).resolve())
            row.update(published=args.published.isoformat(), cutoff=cutoff,
                       relation=args.relation, standing=args.standing)
            if args.doi or args.arxiv:
                identity, header = receipt(args)
                row.update(identity)
                if lookup:
                    if datacite_file:
                        record = registry_record(row["doi"], datacite_file, "datacite")
                    else:
                        record = registry_record(row["doi"], crossref_file)
                    title = normalized(record["title"]).casefold()
                    if title not in normalized(header).casefold():
                        provider_name = record.get("provider", "crossref").title()
                        raise ValueError(f"{provider_name} title mismatch. Check edition, title and local file.")
                    row["registry"] = record
                    from citation_fields import compare_reference
                    expected_meta = dict(
                        doi=row["doi"], year=args.published.year, version=row["version"],
                        authors=args.authors.split(",") if args.authors else None,
                    )
                    for field in ("volume", "issue", "pages", "article_number", "journal"):
                        value = getattr(args, field, None)
                        if value is not None:
                            expected_meta[field] = value
                    observed_meta = dict(record.get("fields") or {})
                    observed_meta.update(
                        doi=row["doi"], year=_registry_year(record), title=record["title"],
                        authors=[{"family": name} for name in record["families"]],
                    )
                    row["metadata_checks"] = compare_reference(expected_meta, observed_meta)
                    row["identity_resolution"] = provider_receipt(
                        record.get("provider", "crossref" if not datacite_file else "datacite"),
                        "resolved", row["doi"], url=record.get("url"),
                        sha256=record.get("sha256"), checked_at=record.get("checked"),
                        agency=record.get("agency"),
                    )
                    if args.authors is not None:
                        cited = [author_key(a) for a in args.authors.split(",")]
                        if not all(cited):
                            raise ValueError("Supply nonempty cited family names")
                        row["cited_families"] = cited
                        row["author_match"] = ("unavailable" if not record["families"] else
                                               "matched" if cited == record["families"] else "mismatch")
                    provider_name = record.get("provider", "crossref").title()
                    print(provider_name, record["title"], record.get("published"), record["notices"])
                key = "arxiv" if args.arxiv else "doi"
                for previous in rows:
                    if previous.get(key) == row[key] and previous["version"] == row["version"]:
                        if row["retrieved"] < previous["retrieved"]:
                            raise ValueError("Cannot supersede a newer receipt")
                        if (previous["sha256"] != row["sha256"] or previous["standing"] != row["standing"]
                                or previous.get("source_path") != row.get("source_path")
                                or (previous.get("author_match") in ("unavailable", "mismatch")
                                    and row.get("author_match") == "matched"
                                    and previous.get("passage") == row.get("passage"))):
                            previous["superseded"] = True
            audit["cutoff"] = cutoff
    elif args.query or args.passage or any(fields):
        raise ValueError("Provide the URL or record only the limitation")
    if row.get("registry"):
        # Apply updates across claims sharing the same DOI. A silent response
        # cannot clear an earlier retraction or expression of concern.
        notices = audit.setdefault("registry_notices", {}).setdefault(row["doi"], [])
        for notice in row["registry"]["notices"]:
            if notice not in notices:
                notices.append(notice)
        for group in audit["literature"].values():
            for old in group:
                if old.get("doi") == row["doi"]:
                    old["notices"] = notices
    if row.get("doi"):
        row["notices"] = audit.get("registry_notices", {}).get(row["doi"], [])
    if row not in rows:
        rows.append(row)

def unresolved_notices(row):
    for notice in row.get("notices", []):
        if notice["kind"] == "correction" and row.get("standing") == "corrected":
            continue
        yield notice


def eligible(row):
    if "conflict" in (row.get("metadata_checks") or {}).values():
        return False
    resolution = row.get("identity_resolution")
    if isinstance(resolution, dict) and resolution.get("status") != "resolved":
        return False
    registry = row.get("registry")
    if isinstance(registry, dict):
        if registry.get("citable") is False:
            return False
        if isinstance(resolution, dict) and resolution.get("sha256") and resolution["sha256"] != registry.get("sha256"):
            return False
    if row.get("cited_families") and (registry or {}).get("families") != row["cited_families"]:
        return False
    if row.get("author_match") not in ("matched", "not_requested") or (row.get("cited_families") and row.get("author_match") != "matched"):
        return False
    if (urlparse(row.get("url") or "").hostname in ("arxiv.org","www.arxiv.org","export.arxiv.org")
            and not row.get("arxiv")):
        return False
    return bool(not row.get("superseded") and not any(unresolved_notices(row)) and row.get("sha256") and row.get("locations") and
                row.get("standing") in ("current", "corrected") and
                row.get("published") and row.get("cutoff") and row["published"] <= row["cutoff"])


def receipt_issues(claim, rows):
    for row in rows:
        if row.get("superseded"):
            continue
        resolution = row.get("identity_resolution")
        if isinstance(resolution, dict):
            status = resolution.get("status")
            if status not in PROVIDER_STATES:
                yield f"Check prior work for {claim.id}: invalid source identity state"
            elif status != "resolved":
                yield f"Check prior work for {claim.id}: source identity is {status}; resolve or record a limitation"
            registry = row.get("registry")
            if (isinstance(registry, dict) and resolution.get("sha256")
                    and resolution["sha256"] != registry.get("sha256")):
                yield f"Check prior work for {claim.id}: registry receipt digest mismatch"
        registry = row.get("registry")
        if isinstance(registry, dict) and registry.get("citable") is False:
            reason = registry.get("non_citable_reason") or "registry record is not citable support"
            yield f"Check prior work for {claim.id}: {reason}"


def source_issues(claim, rows):
    yield from receipt_issues(claim, rows)
    for row in rows:
        if row.get("source_path") and not row.get("superseded"):
            try:
                valid = sha256(Path(row["source_path"]).read_bytes()).hexdigest() == row["sha256"]
            except OSError:
                valid = False
            if not valid:
                yield f"Source changed or missing for {claim.id}. Recheck {row.get('doi') or row.get('arxiv')} and refresh the receipt."


_DOI_IN_TEXT = re.compile(r"10\.[0-9]{4,9}/[^\s\]\[()<>\"']+", re.I)
_ARXIV_IN_TEXT = re.compile(r"(?:arxiv\s*[:.]\s*|arxiv\.org/(?:abs|pdf)/)([0-9]{4}\.[0-9]{4,5}|[a-zA-Z.-]+/[0-9]{7})(v[1-9][0-9]*)?", re.I)


def rendered_citation_issues(audit, text):
    """Re-derive rendered DOI/arXiv identifiers against current receipts."""
    if not isinstance(text, str) or not text:
        return
    rows = [row for group in audit.get("literature", {}).values() for row in group]
    by_doi, by_arxiv, notices = {}, {}, set()
    for row in rows:
        if row.get("doi"):
            by_doi.setdefault(doi_key(row["doi"]), []).append(row)
        if row.get("arxiv"):
            value = str(row["arxiv"]).casefold()
            base = re.sub(r"v[0-9]+$", "", value)
            by_arxiv.setdefault(value, []).append(row)
            by_arxiv.setdefault(base, []).append(row)
        for notice in row.get("notices", []) or []:
            if notice.get("doi"):
                notices.add(doi_key(notice["doi"]))
    for match in _DOI_IN_TEXT.finditer(text):
        token = match.group().rstrip(".,;:)]}")
        key = doi_key(token)
        if key in notices or key in by_doi:
            if key in notices and key not in by_doi:
                continue
            claim = type("Claim", (), {"id": "rendered"})()
            if not any(not row.get("superseded") and not list(receipt_issues(claim, [row]))
                       for row in by_doi.get(key, [])):
                yield f"Rendered citation DOI {token} lacks a current receipt"
        else:
            yield f"Rendered citation DOI {token} lacks a recorded receipt"
    for match in _ARXIV_IN_TEXT.finditer(text):
        identifier = (match.group(1) + (match.group(2) or "")).casefold()
        base = re.sub(r"v[0-9]+$", "", identifier)
        candidates = by_arxiv.get(identifier, [])
        if not candidates and not match.group(2):
            candidates = by_arxiv.get(base, [])
        if not candidates:
            yield f"Rendered citation arXiv {identifier} lacks a recorded receipt"
        else:
            claim = type("Claim", (), {"id": "rendered"})()
            if not any(not row.get("superseded") and not list(receipt_issues(claim, [row]))
                       for row in candidates):
                yield f"Rendered citation arXiv {identifier} lacks a current receipt"

def literature_issues(claim, rows):
    yield from source_issues(claim, rows)
    if not rows:
        yield f"Check prior work for {claim.id} or record the search limitation"
    elif claim.status in ("supported", "invalid"):
        for row in rows:
            if not row.get("superseded"):
                if row.get("author_match") in ("unavailable", "mismatch"):
                    yield f"Check prior work for {claim.id}: author metadata {row['author_match']}"
                for notice in unresolved_notices(row):
                    yield f"Check prior work for {claim.id}: {notice['kind']} {notice['doi']}. Inspect the notice or narrow the claim."
        relations = {r.get("relation") for r in rows if eligible(r)}
        expected = "supports" if claim.status == "supported" else "contradicts"
        if expected not in relations:
            yield f"Check prior work for {claim.id}: need a dated, passage-matched source that {expected} the claim"
        if {"supports", "contradicts"} <= relations:
            yield f"Conflicting sources for {claim.id}. Narrow the claim or mark it weak."


def describe_work(row):
    if not row.get("sha256"):
        return "unmatched source" if row.get("url") else "search limitation"
    state = "eligible" if eligible(row) else "context only"
    if row.get("superseded"):
        state = "superseded"
    if row.get("arxiv"):
        state += f" · arXiv:{row['arxiv']} · retrieved {row['retrieved']} (reviewer recorded)"
    if row.get("doi"):
        state += f" · DOI {row['doi']} · {row['version']} · retrieved {row['retrieved']} (reviewer recorded)"
    if row.get("registry"):
        record = row["registry"]
        if row.get("metadata_checks", {}).get("year") == "conflict":
            state += " · check differing publication years"
        provider = record.get("provider", "crossref")
        label = "Crossref" if provider == "crossref" else "DataCite" if provider == "datacite" else provider
        if record.get("citable") is False:
            state += " · non-citable registry record"
        state += f" · {label} ({record['origin']}) {record['title']} · {record['checked']}"
    if isinstance(row.get("identity_resolution"), dict):
        state += " · identity " + str(row["identity_resolution"].get("status"))
    if "author_match" in row:
        state += " · authors " + row["author_match"]
    for notice in row.get("notices", []):
        state += f" · {notice['kind']} {notice['doi']}"
    location = ", ".join(row["locations"])
    return f"{row['published']} · cutoff {row['cutoff']} · {row['standing']} · {row['relation']} · {location} · {state}"


def locate(lines, query, limit):
    """Rank nonempty source lines with BM25. Return small, distinct reading windows."""
    from collections import Counter
    from math import log1p

    def tokenize(text):
        return re.findall(r"[^\W_]+(?:[.-]\d+)*", text.casefold())

    terms = set(tokenize(query))
    if not terms or not 1 <= limit <= 20:
        raise ValueError("Supply search terms and a limit between 1 and 20")
    entries = []
    frequency = Counter()
    for i, line in enumerate(lines):
        tokens = tokenize(line)
        if not tokens:
            continue
        counts = Counter(t for t in tokens if t in terms)
        entries.append((i, counts, len(tokens)))
        frequency.update(counts.keys())
    size = len(entries)
    if not frequency:
        # Retry only after a miss. These are retrieval cues, never evidence of equivalence.
        groups = ({"validation", "holdout", "heldout"}, {"tuning", "hyperparameter", "hyperparameters"},
                  {"runtime", "latency"}, {"ablation", "ablations"})
        expanded = terms.union(*(group for group in groups if group & terms))
        return locate(lines, " ".join(sorted(expanded)), limit) if expanded != terms else []
    mean = sum(length for _, _, length in entries) / size
    weight = {t: log1p((size - n + 0.5) / (n + 0.5)) for t, n in frequency.items()}
    hits = []
    for i, counts, length in entries:
        if counts:
            norm = 1.2 * (0.25 + 0.75 * length / mean)
            score = sum(weight[t] * n * 2.2 / (n + norm) for t, n in counts.items())
            hits.append((-score, i))
    windows = []
    for _, i in sorted(hits):
        start, end = max(1, i), min(len(lines), i + 2)
        if all(end < a or start > b for a, b, _ in windows):
            windows.append((start, end, i + 1))
            if len(windows) == limit:
                break
    return windows


# Narrow checks on explicit assertions. Leave open-ended reasoning to the reviewer.
NUMBER = r"[+−-]?\d+(?:\.\d+)?"
RANGE_NUMBER = r"[+−-]?(?:\d{1,3}(?:,\d{3})+|\d+)(?:\.\d+)?"
UNIT = r"(?:%|ms|s|kg|mg|mb|gb|hz|khz|mhz|ghz|mm|cm|km|m|points?)"
RANGE = re.compile(
    rf"\bfrom\s+({RANGE_NUMBER})(?:\s*({UNIT}))?\s+to\s+({RANGE_NUMBER})(?:\s*({UNIT}))?(?!\w|[.,]\d)", re.I)
SMALL_NUMBERS = "zero one two three four five six seven eight nine ten".split()
AMOUNT = "|".join([NUMBER, *SMALL_NUMBERS])
SIGNED = re.compile(
    rf"\bsigned change (?:was|is|of)\s+({NUMBER})(?![\d]|[.,]\d)\s*(%|percentage points?|points?|pp)?", re.I)
TREND = re.compile(
    r"\b(?:(rose|risen?|rises?|increased?|increase[sd]?|grew|grown?|grows?|climbed|climbs?)"
    r"|(fell|fallen?|falls?|decreased?|decrease[sd]?|dropped?|drops?|declined?|declines?))"
    rf"\s+(?:from\s+(?=[+−\d-])|by\s+({AMOUNT})\s*(percentage points?|points?|pp|%)(?!\w))", re.I)
CAUSAL = re.compile(
    r"\b(?:caused by|caused|causes|causally (?:increased|decreased|improved|reduced)|"
    r"(?:prov(?:es?|ed|ing)|establish(?:es|ed|ing)?|demonstrat(?:es?|ed|ing)|confirm(?:s|ed|ing)?)"
    r"\s+(?:(?:a|the)\s+)?causal (?:effect|link|relationship|impact)|"
    r"(?:proves?|establishes?|demonstrates?) causality)\b", re.I)
NEGATED = re.compile(r"\b(?:no evidence (?:of|for|that)|not|never|cannot|no|without|neither|unlikely to|fails? to)\s+(?:\w+\s+){0,2}$", re.I)


def affirmative(pattern, text):
    if pattern is TREND:
        from negation import trend_negated
        from uncertainty import trend_uncertain
        return [m for m in pattern.finditer(text)
                if not trend_negated(text[:m.start()]) and not trend_uncertain(text[:m.start()])]
    if pattern is CAUSAL:
        from negation import trend_negated
        from uncertainty import trend_uncertain
        return [m for m in pattern.finditer(text)
                if not (NEGATED.search(text[:m.start()]) or trend_negated(text[:m.start()])
                        or trend_uncertain(text[:m.start()]))]
    return [m for m in pattern.finditer(text) if not NEGATED.search(text[:m.start()])]


def endpoints(match):
    return tuple(Decimal(match[i].replace("−", "-").replace(",", "")) for i in (1, 3))


def units(match):
    return {(match[i] or "").lower() for i in (2, 4)} - {""}


def check_assertions(point, passage, calculation):
    """Screen supported verdicts with one explicit before/after comparison."""
    if affirmative(CAUSAL, point) and not affirmative(CAUSAL, passage):
        raise ValueError("Unsupported causal inference. Cite direct causal evidence or limit the observation.")
    trends = affirmative(TREND, point)
    signed = affirmative(SIGNED, point)
    from negation import trend_negated
    from uncertainty import trend_uncertain
    raw_trends = list(TREND.finditer(point))
    if not trends and not signed and raw_trends and any(
            trend_negated(point[:m.start()]) or trend_uncertain(point[:m.start()]) for m in raw_trends):
        if affirmative(TREND, passage) or affirmative(SIGNED, passage):
            raise ValueError("Negated or uncertain comparison cannot be verified against a positive change")
        return
    if not trends and not signed:
        return
    sources = list(RANGE.finditer(passage))
    claims = list(RANGE.finditer(point))
    if len(trends) + len(signed) > 1 or len(sources) > 1 or len(claims) > 1:
        raise ValueError("Split comparisons and cite one source range per point")
    if not sources:
        raise ValueError("Cite the source endpoints for this comparison or mark uncertain")
    source = sources[0]
    prefix = passage[:source.start()]
    if trend_negated(prefix) or trend_uncertain(prefix):
        raise ValueError("Negated or uncertain source cannot establish a definite change")
    before, after = endpoints(source)
    if claims and endpoints(claims[0]) != (before, after):
        raise ValueError("Comparison endpoints disagree with cited evidence")
    if len(units(source)) > 1 or (claims and units(claims[0]) != units(source)):
        raise ValueError("Check comparison units against the source before verifying")
    delta = after - before
    operation = calculation.get("operation")
    if operation in ("difference", "percent"):
        if tuple(map(Decimal, calculation["values"])) != (after, before):
            raise ValueError("Recheck math operands. Use final value first, then initial value.")
    if signed:
        amount = Decimal(signed[0][1].replace("−", "-"))
        if signed[0][2] == "%" and before <= 0:
            raise ValueError("Relative change requires a positive baseline")
        expected = delta * 100 / before if signed[0][2] == "%" else delta
        if (amount * expected <= 0 and amount != expected) or abs(expected - amount) > Decimal("0.5").scaleb(amount.as_tuple().exponent):
            raise ValueError("The signed change contradicts the cited values")
        return
    trend = trends[0]
    if (trend[1] and delta <= 0) or (trend[2] and delta >= 0):
        raise ValueError("Comparison direction contradicts the cited values")
    if trend[3]:
        raw = trend[3].lower()
        amount = Decimal(SMALL_NUMBERS.index(raw) if raw in SMALL_NUMBERS else raw.replace("−", "-"))
        if trend[4] == "%":
            if before <= 0:
                raise ValueError("Relative change requires a positive baseline. Check units.")
            expected = abs(delta) * 100 / before
        else:
            if units(source) - {"%", "point", "points"}:
                raise ValueError("Point change is incompatible with source units")
            expected = abs(delta)
        # Allow rounding to the precision actually printed by the reviewer.
        if abs(expected - amount) > Decimal("0.5").scaleb(amount.as_tuple().exponent):
            raise ValueError("Change magnitude disagrees with cited values. Check percent versus points.")


def reduction_bounds(baseline, proposed):
    """Inclusive bounds for positive baseline and nonnegative latency, in percent."""
    from fractions import Fraction
    low, high = map(Fraction,baseline)
    a,b = map(Fraction,proposed)
    if not 0 < low <= high or not 0 <= a <= b:
        raise ValueError("Check the positive baseline and ordered reading bounds")
    return 100*(1-b/low),100*(1-a/high)


def retraction_sweep(dois, *, dry_run=True, fetch=None):
    """Opt-in batch DOI retraction check with an exact zero-network dry run."""
    if not isinstance(dois, list):
        raise ValueError("Supply a list of DOIs")
    clean, invalid = [], []
    for raw in dois:
        if not isinstance(raw, str) or not raw.strip():
            invalid.append(str(raw))
            continue
        key = doi_key(raw)
        if not re.fullmatch(r"10\.\d{4,9}/\S+", key):
            invalid.append(raw)
            continue
        if key not in clean:
            clean.append(key)
    clean.sort()
    result = dict(dry_run=bool(dry_run), dois=clean, invalid=invalid, results={})
    if dry_run:
        return result
    if fetch is None:
        def fetch(identifier):
            return registry_record(identifier, None)
    for identifier in clean:
        try:
            record = fetch(identifier)
        except Exception:
            result["results"][identifier] = dict(status="unknown", reason="provider unavailable")
            continue
        kinds = [str(n.get("kind", "")).lower() for n in record.get("notices", []) if isinstance(n, dict)]
        if any("retract" in kind for kind in kinds):
            status = "retracted"
        elif any("concern" in kind or "dispute" in kind for kind in kinds):
            status = "concern"
        elif any("correct" in kind or "errat" in kind for kind in kinds):
            status = "corrected"
        else:
            status = "current"
        result["results"][identifier] = dict(status=status, notices=record.get("notices", []),
                                                title=record.get("title"))
    return result
