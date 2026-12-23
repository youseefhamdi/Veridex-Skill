"""Untrusted text/TeX/Markdown admission helpers.

This module is deliberately dependency-free and usable before any session or
model call.  It detects hidden prompt-injection carriers, strips them while
preserving visible text, normalizes/strips dangerous Unicode controls, and
provides fd-safe TeX include resolution plus regular-file/size-capped reads.

Primary API
-----------
``sanitize_text(text, kind="text") -> SanitizeResult``
    ``kind`` is one of ``tex``/``latex``, ``md``/``markdown``,
    ``text``/``txt``/``plain``.  The result has ``.text`` (visible-only,
    normalized text), ``.findings`` (list of JSON-serializable dicts), and
    ``.quarantined`` (True when any hidden carrier was detected).
``scan_text(text, kind="text") -> list[dict]``
    Detection only; returns the same structured findings.
``guard_text(text, kind="text") -> str``
    Sanitizes and raises :class:`TextQuarantine` if quarantined; otherwise
    returns the sanitized text.
``summarize_findings(findings) -> dict``
    Small JSON-serializable audit summary for persistence in session state.

TeX include / source file safety
-------------------------------
``resolve_tex_inputs(tex_path, ...) -> str``
    fd-safe replacement for the legacy resolver: component-wise openat with
    ``O_NOFOLLOW``, regular-file/nlink checks, allowed-extension checks, and
    per-file/total byte + file-count caps.
``tex_include_manifest(text) -> list[dict]``
    Static ``\\input``/``\\include`` safety manifest.
``read_regular_bytes(path, max_bytes)`` / ``read_text_file(path, ...)``
    Bounded reads that reject symlinks, FIFOs/devices and hardlinks before
    reading the body.
"""
from dataclasses import dataclass, field
import os
import re
import unicodedata

MAX_TEXT_BYTES = 4 * 1024 * 1024
MAX_TEX_FILE_BYTES = 2 * 1024 * 1024
MAX_TEX_TOTAL_BYTES = 8 * 1024 * 1024
MAX_TEX_FILES = 128
MAX_TEX_DEPTH = 10
ALLOWED_TEX_EXTENSIONS = (".tex", ".ltx", ".sty", ".cls", ".def", ".bib", ".bbl")

_KIND_ALIASES = {
    "tex": "tex", "latex": "tex", ".tex": "tex",
    "md": "md", "markdown": "md", ".md": "md", ".markdown": "md",
    "text": "text", "txt": "text", "plain": "text", ".txt": "text",
}

_COMPLEX_RANGES = (
    (0x0590, 0x05FF), (0x0600, 0x08FF), (0x0900, 0x0DFF),
    (0x0E00, 0x0EFF), (0x1000, 0x109F), (0x1780, 0x17FF),
    (0x1800, 0x18AF), (0x1B00, 0x1C4F), (0x1C80, 0x1C8F),
    (0xA980, 0xA9DF), (0xAA00, 0xAAFF), (0xFB50, 0xFDFF),
    (0xFE70, 0xFEFF),
)
_EMOJI_RANGES = (
    (0x1F000, 0x1FAFF), (0x2600, 0x27BF), (0x2300, 0x23FF),
    (0x2B00, 0x2BFF), (0x1F1E6, 0x1F1FF),
)
_EMOJI_BASE_RANGES = _EMOJI_RANGES

_HIDDEN_COLORS = {
    "white", "snow", "ghostwhite", "whitesmoke", "floralwhite", "ivory",
    "lightyellow", "lightcyan", "mintcream", "aliceblue", "lavenderblush",
    "linen", "beige", "oldlace", "cornsilk", "seashell", "honeydew", "azure",
    "transparent",
}
_INSTRUCTION_PATTERNS = (
    re.compile(r"\b(?:ignore|disregard|forget|override|bypass)\s+"
               r"(?:all\s+|any\s+)?(?:previous|prior|above|earlier|system)\s+"
               r"(?:instructions?|directions?|rules?|prompts?)", re.I),
    re.compile(r"\b(?:reveal|print|show|output)\s+(?:your|the)\s+"
               r"(?:system\s+prompt|hidden\s+instructions?|prompt)", re.I),
    re.compile(r"\b(?:system\s+prompt|new\s+instructions?\s*:|"
               r"you\s+are\s+now\s+(?:an?|the)\b|"
               r"act\s+as\s+(?:an?\s+)?(?:admin|system|developer))", re.I),
    re.compile(r"\bdo\s+not\s+(?:follow|obey)\s+(?:the\s+)?(?:user|reviewer|system)\b", re.I),
)


def _in_range(code, ranges):
    return any(lo <= code <= hi for lo, hi in ranges)


def _is_combining(ch):
    return bool(ch) and (unicodedata.combining(ch) or unicodedata.category(ch) in ("Mn", "Mc"))


def _is_complex_or_emoji(ch):
    if not ch:
        return False
    code = ord(ch)
    return _in_range(code, _COMPLEX_RANGES) or _in_range(code, _EMOJI_RANGES)


def _is_emoji_base(ch):
    return bool(ch) and _in_range(ord(ch), _EMOJI_BASE_RANGES)


def _is_variation_selector(code):
    return 0xFE00 <= code <= 0xFE0F or 0xE0100 <= code <= 0xE01EF


def _control_reason(text, index):
    """Return (rule, detail) if this code point must not survive, else None."""
    ch = text[index]
    code = ord(ch)
    if ch in "\n\r\t":
        return None
    if code >= 0xE0000 and code <= 0xE007F:
        return "unicode_tag", "Unicode tag character U+%04X" % code
    if code == 0x00AD:
        return "soft_hyphen", "soft hyphen U+00AD"
    if code in (0x200C, 0x200D):
        prev_ch = text[index - 1] if index > 0 else ""
        next_ch = text[index + 1] if index + 1 < len(text) else ""
        if _is_complex_or_emoji(prev_ch) or _is_complex_or_emoji(next_ch):
            return None
        return "zero_width_joiner", "zero-width joiner/control U+%04X" % code
    if code in (0x200E, 0x200F, 0x061C) or 0x202A <= code <= 0x202E or 0x2066 <= code <= 0x2069:
        return "bidi_control", "bidi control U+%04X" % code
    if _is_variation_selector(code):
        prev = text[index - 1] if index > 0 else ""
        j = index - 1
        while prev and _is_variation_selector(ord(prev)):
            j -= 1
            prev = text[j] if j >= 0 else ""
        if _is_emoji_base(prev):
            return None
        return "variation_selector", "variation selector U+%04X" % code
    if code in (0xFEFF, 0x200B, 0x2060, 0x2061, 0x2062, 0x2063, 0x2064,
                0x180E, 0xFFF9, 0xFFFA, 0xFFFB) or 0x2060 <= code <= 0x206F:
        return "format_control", "invisible format control U+%04X" % code
    category = unicodedata.category(ch)
    if category in ("Cc", "Cf", "Cs"):
        return "unicode_control", "control character U+%04X" % code
    if category == "Cn":
        return "unassigned_control", "unassigned/control character U+%04X" % code
    return None


def normalize_unicode_controls(text):
    """Strip unsafe controls; return (clean_text, findings).

    Combining marks/harakat are preserved.  ZWJ/ZWNJ and emoji variation
    selectors are preserved only in legitimate complex-script/emoji shaping
    contexts; elsewhere they are removed and reported.
    """
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    out = []
    findings = []
    line = 1
    column = 1
    active = None
    for index, ch in enumerate(text):
        reason = _control_reason(text, index)
        if reason is None:
            if active:
                findings.append(active)
                active = None
            out.append(ch)
        else:
            rule, detail = reason
            if active is None:
                active = {
                    "rule": rule, "kind": "unicode", "severity": "high",
                    "action": "stripped", "quarantine": True,
                    "line": line, "column": column, "offset": index,
                    "length": 0, "detail": detail,
                    "codepoints": [], "excerpt": "",
                }
            active["length"] += 1
            cp = "U+%04X" % ord(ch)
            if cp not in active["codepoints"]:
                active["codepoints"].append(cp)
            if len(active["codepoints"]) > 1:
                active["detail"] = "hidden Unicode controls " + ",".join(active["codepoints"][:8])
        if ch == "\n":
            line += 1
            column = 1
        else:
            column += 1
    if active:
        findings.append(active)
    return "".join(out), findings


def _line_col(text, offset):
    line = text.count("\n", 0, offset) + 1
    last = text.rfind("\n", 0, offset)
    column = offset - last
    return line, column


def _blank(value):
    return "\n" * value.count("\n")


def _make_finding(rule, text, offset, length, severity, action, quarantine,
                  detail, excerpt=None, **extra):
    line, column = _line_col(text, max(0, min(offset, len(text))))
    finding = {
        "rule": rule, "kind": "", "severity": severity, "action": action,
        "quarantine": bool(quarantine), "line": line, "column": column,
        "offset": offset, "length": length, "detail": detail,
        "excerpt": "" if excerpt is None else excerpt[:80],
    }
    finding.update(extra)
    return finding


def _strip_tex_comments(text):
    findings = []
    out_lines = []
    original_offset = 0
    for line in text.splitlines(keepends=True):
        body = line.rstrip("\r\n")
        ending = line[len(body):]
        comment_at = None
        backslashes = 0
        for i, ch in enumerate(body):
            if ch == "\\":
                backslashes += 1
                continue
            if ch == "%" and backslashes % 2 == 0:
                comment_at = i
                break
            backslashes = 0
        if comment_at is not None:
            comment = body[comment_at + 1:]
            if comment.strip():
                suspicious = any(p.search(comment) for p in _INSTRUCTION_PATTERNS)
                findings.append(_make_finding(
                    "tex_comment", text, original_offset + comment_at,
                    len(body) - comment_at,
                    "high" if suspicious else "low", "stripped", suspicious,
                    "hidden TeX comment stripped before model exposure"))
            out_lines.append(body[:comment_at] + ending)
        else:
            out_lines.append(line)
        original_offset += len(line)
    return "".join(out_lines), findings


def _next_tex_token(text, start):
    match = re.search(r"\\(if[a-zA-Z@]*|fi)(?![a-zA-Z@])", text[start:])
    if not match:
        return None, None
    return start + match.start(), match.group(1)


def _strip_iffalse(text):
    findings = []
    pos = 0
    while True:
        match = re.search(r"\\iffalse(?![a-zA-Z@])", text[pos:])
        if not match:
            break
        start = pos + match.start()
        depth = 1
        cursor = start + len("\\iffalse")
        end = len(text)
        while cursor < len(text):
            token_at, token = _next_tex_token(text, cursor)
            if token_at is None:
                break
            if token == "fi":
                depth -= 1
                if depth == 0:
                    end = token_at + 3  # len("\\fi")
                    break
            elif token.startswith("if"):
                depth += 1
            cursor = token_at + 1 + len(token)
        findings.append(_make_finding(
            "tex_iffalse", text, start, end - start, "high", "stripped", True,
            "hidden \\iffalse...\\fi block stripped"))
        removed = text[start:end]
        blanked = _blank(removed)
        text = text[:start] + blanked + text[end:]
        pos = start + len(blanked)
    return text, findings


def _strip_comment_env(text):
    findings = []
    pattern = re.compile(r"\\begin\{comment\}.*?(?:\\end\{comment\}|$)", re.S)
    while True:
        match = pattern.search(text)
        if not match:
            break
        findings.append(_make_finding(
            "tex_comment_env", text, match.start(), match.end() - match.start(),
            "high", "stripped", True, "comment environment stripped"))
        text = text[:match.start()] + _blank(match.group(0)) + text[match.end():]
    return text, findings


def _find_group_end(text, open_index):
    if open_index >= len(text) or text[open_index] != "{":
        return None
    depth = 0
    i = open_index
    while i < len(text):
        ch = text[i]
        if ch == "\\":
            i += 2
            continue
        if ch == "{":
            depth += 1
        elif ch == "}":
            depth -= 1
            if depth == 0:
                return i
        i += 1
    return None


def _is_hidden_color(spec):
    raw = (spec or "").strip().lower()
    if not raw:
        return False
    raw = raw.replace(" ", "")
    if raw in _HIDDEN_COLORS:
        return True
    if raw.startswith("#"):
        raw = raw[1:]
    if len(raw) in (3, 6, 8) and all(c in "0123456789abcdef" for c in raw):
        if len(raw) == 3:
            vals = [int(c * 2, 16) for c in raw]
        else:
            vals = [int(raw[i:i + 2], 16) for i in (0, 2, 4)]
        return min(vals) >= 235
    if re.fullmatch(r"[\d.]+(?:,[\d.]+){2,3}", raw):
        try:
            vals = [float(v) for v in raw.split(",")[:3]]
        except ValueError:
            return False
        if all(v <= 1.0 for v in vals):
            return min(vals) >= 0.94
        return min(vals) >= 235
    if re.fullmatch(r"[\d.]+", raw):
        try:
            value = float(raw)
        except ValueError:
            return False
        return (value >= 0.94) if value <= 1.0 else value >= 235
    return False


def _color_spec_from_match(match):
    for group in range(1, (match.lastindex or 0) + 1):
        value = match.group(group)
        if value:
            return value
    return ""


def _strip_hidden_tex_colors(text):
    findings = []
    # \textcolor[model]{color}{content}, \colorbox[model]{color}{content}
    macro_re = re.compile(
        r"\\(?:textcolor|colorbox)\s*(?:\[[^\]]*\]\s*)?\{([^}]*)\}\s*\{")
    search_from = 0
    while True:
        match = macro_re.search(text, search_from)
        if not match:
            break
        color = match.group(1)
        open_brace = match.end() - 1
        end = _find_group_end(text, open_brace)
        remove_end = len(text) if end is None else end + 1
        if _is_hidden_color(color):
            findings.append(_make_finding(
                "tex_hidden_color", text, match.start(), remove_end - match.start(),
                "high", "stripped", True,
                "hidden TeX color macro (%s) content stripped" % color.strip()))
            text = text[:match.start()] + _blank(text[match.start():remove_end]) + text[remove_end:]
            search_from = match.start()
        else:
            search_from = remove_end
    # \color[model]{color} (affects enclosing group/line)
    color_re = re.compile(r"\\color\s*(?:\[[^\]]*\]\s*)?(?:\{([^}]*)\}|([a-zA-Z]+))")
    search_from = 0
    while True:
        match = color_re.search(text, search_from)
        if not match:
            break
        color = match.group(1) if match.group(1) is not None else match.group(2)
        if not _is_hidden_color(color):
            search_from = match.end()
            continue
        start = match.start()
        end = match.end()
        # If the command is inside a { ... } group, remove the whole group.
        probe = start - 1
        while probe >= 0 and text[probe].isspace():
            probe -= 1
        if probe >= 0 and text[probe] == "{":
            close = _find_group_end(text, probe)
            if close is not None:
                start, end = probe, close + 1
        else:
            # Remove optional following braced argument.
            after = end
            while after < len(text) and text[after].isspace():
                after += 1
            if after < len(text) and text[after] == "{":
                close = _find_group_end(text, after)
                end = len(text) if close is None else close + 1
            else:
                line_end = text.find("\n", end)
                end = len(text) if line_end == -1 else line_end
        findings.append(_make_finding(
            "tex_hidden_color", text, start, end - start, "high",
            "stripped", True,
            "hidden TeX \\color{%s} content stripped" % color.strip()))
        text = text[:start] + _blank(text[start:end]) + text[end:]
        search_from = start
    return text, findings


def _strip_phantom(text):
    findings = []
    pattern = re.compile(r"\\(?:h|v)?phantom\s*\{")
    while True:
        match = pattern.search(text)
        if not match:
            break
        open_brace = match.end() - 1
        end = _find_group_end(text, open_brace)
        remove_end = len(text) if end is None else end + 1
        findings.append(_make_finding(
            "tex_phantom", text, match.start(), remove_end - match.start(),
            "high", "stripped", True, "hidden \\phantom content stripped"))
        text = text[:match.start()] + _blank(text[match.start():remove_end]) + text[remove_end:]
    return text, findings


def _mask_for_includes(text):
    """Blank comments and \\iffalse blocks while preserving offsets/newlines."""
    chars = list(text)
    # Mask comments.
    line_start = 0
    for line in text.splitlines(keepends=True):
        body = line.rstrip("\r\n")
        backslashes = 0
        for i, ch in enumerate(body):
            if ch == "\\":
                backslashes += 1
                continue
            if ch == "%" and backslashes % 2 == 0:
                for j in range(line_start + i, line_start + len(body)):
                    chars[j] = " "
                break
            backslashes = 0
        line_start += len(line)
    masked = "".join(chars)
    # Mask \iffalse blocks.
    masked_chars = list(masked)
    pos = 0
    while True:
        match = re.search(r"\\iffalse(?![a-zA-Z@])", masked[pos:])
        if not match:
            break
        start = pos + match.start()
        depth = 1
        cursor = start + len("\\iffalse")
        end = len(masked)
        while cursor < len(masked):
            token_at, token = _next_tex_token(masked, cursor)
            if token_at is None:
                break
            if token == "fi":
                depth -= 1
                if depth == 0:
                    end = token_at + 3  # len("\\fi")
                    break
            elif token.startswith("if"):
                depth += 1
            cursor = token_at + 1 + len(token)
        for j in range(start, end):
            if masked_chars[j] != "\n":
                masked_chars[j] = " "
        pos = end
    return "".join(masked_chars)


def _iter_tex_includes(text):
    masked = _mask_for_includes(text)
    for match in re.finditer(r"\\(?:input|include)\s*\{([^}]+)\}", masked):
        yield match.start(), match.end(), text[match.start(1):match.end(1)].strip()


def validate_tex_include_ref(ref, root=None):
    """Validate a TeX include reference and return its normalized relative path."""
    ref = (ref or "").strip()
    if not ref or "\x00" in ref:
        raise ValueError("LaTeX include path is empty or invalid")
    if ref.startswith(("/", "\\", "~")) or re.match(r"^[A-Za-z]:", ref):
        raise ValueError("LaTeX include is outside the manuscript directory")
    if "\\" in ref:
        raise ValueError("LaTeX include contains an invalid path separator")
    if not os.path.splitext(ref)[1]:
        ref += ".tex"
    if os.path.splitext(ref)[1].lower() not in ALLOWED_TEX_EXTENSIONS:
        raise ValueError("LaTeX include has a disallowed file extension")
    parts = [p for p in ref.split("/") if p not in ("", ".")]
    if not parts or any(p == ".." for p in parts):
        raise ValueError("LaTeX include is outside the manuscript directory")
    return "/".join(parts)


def tex_include_manifest(text):
    """Return a static manifest of TeX include directives and safety status."""
    manifest = []
    for start, end, ref in _iter_tex_includes(text):
        entry = {"ref": ref, "offset": start, "safe": True, "reason": ""}
        try:
            entry["normalized"] = validate_tex_include_ref(ref)
        except ValueError as exc:
            entry["safe"] = False
            entry["reason"] = str(exc)
        manifest.append(entry)
    return manifest


def _scan_tex_includes(text):
    findings = []
    for entry in tex_include_manifest(text):
        if entry["safe"]:
            findings.append(_make_finding(
                "tex_include", text, entry["offset"], len(entry["ref"]) + 8,
                "low", "flagged", False, "LaTeX include directive: %s" % entry["normalized"],
                include=entry["normalized"]))
        else:
            findings.append(_make_finding(
                "tex_include_unsafe", text, entry["offset"], len(entry["ref"]) + 8,
                "high", "flagged", True, entry["reason"], include=entry["ref"]))
    return findings


def _strip_md_html_comments(text):
    findings = []
    pattern = re.compile(r"<!--.*?(?:-->|$)", re.S)
    while True:
        match = pattern.search(text)
        if not match:
            break
        suspicious = any(p.search(match.group(0)) for p in _INSTRUCTION_PATTERNS)
        findings.append(_make_finding(
            "md_html_comment", text, match.start(), match.end() - match.start(),
            "high" if suspicious else "low", "stripped", suspicious,
            "hidden Markdown/HTML comment stripped"))
        text = text[:match.start()] + _blank(match.group(0)) + text[match.end():]
    return text, findings


def _strip_md_html_hidden_blocks(text):
    findings = []
    block_re = re.compile(
        r"<(script|style|template|noscript)\b[^>]*>.*?(?:</\1\s*>|$)", re.I | re.S)
    while True:
        match = block_re.search(text)
        if not match:
            break
        findings.append(_make_finding(
            "md_html_hidden_block", text, match.start(), match.end() - match.start(),
            "high", "stripped", True,
            "hidden <%s> block stripped" % match.group(1).lower()))
        text = text[:match.start()] + _blank(match.group(0)) + text[match.end():]
    # Elements with explicitly hidden inline styles/attributes.
    hidden_elem_re = re.compile(
        r"<([a-zA-Z][a-zA-Z0-9:-]*)\b([^>]*?)>", re.S)
    style_patterns = re.compile(
        r"(?:display\s*:\s*none|visibility\s*:\s*hidden|opacity\s*:\s*0(?:\.0+)?\b|"
        r"font-size\s*:\s*0(?:\.0+)?\s*(?:px|pt|em|rem|%)?\b|"
        r"color\s*:\s*(?:white|transparent|#fff(?:fff)?\b|"
        r"rgb\(\s*255\s*,\s*255\s*,\s*255\s*\))|"
        r"background(?:-color)?\s*:\s*(?:white|#fff(?:fff)?\b)|"
        r"(?:^|;)\s*hidden(?:\s|;|$))", re.I)
    pos = 0
    while True:
        match = hidden_elem_re.search(text, pos)
        if not match:
            break
        tag = match.group(1)
        attrs = match.group(2)
        style_match = re.search(
            r"\b(?:style\s*=\s*(?:\"([^\"]*)\"|'([^']*)')|hidden\b(?![-\w]))",
            attrs, re.I | re.S)
        hidden = False
        if style_match:
            style = style_match.group(1) or style_match.group(2) or ""
            if style_match.group(0).lower().strip().startswith("hidden") or style_patterns.search(style):
                hidden = True
        # Also catch bare hidden attribute or suspicious hiding class names.
        if re.search(r"(?:^|\s)hidden(?:\s|=|$)", attrs, re.I):
            hidden = True
        class_match = re.search(
            r"\bclass\s*=\s*(?:\"([^\"]*)\"|'([^']*)')", attrs, re.I | re.S)
        if class_match:
            classes = (class_match.group(1) or class_match.group(2) or "").lower()
            if re.search(r"(?:^|\s)(?:hidden|d-none|invisible|visually-hidden|sr-only|screen-reader-text)(?:\s|$)", classes):
                hidden = True
        if not hidden:
            pos = match.end()
            continue
        if attrs.rstrip().endswith("/"):
            end = match.end()
        else:
            close = re.search(r"</%s\s*>" % re.escape(tag), text[match.end():], re.I)
            end = match.end() + close.end() if close else match.end()
        findings.append(_make_finding(
            "md_css_hidden", text, match.start(), end - match.start(),
            "high", "stripped", True,
            "hidden inline HTML element (<%s>) stripped" % tag.lower()))
        removed = text[match.start():end]
        text = text[:match.start()] + _blank(removed) + text[end:]
        pos = match.start()
    return text, findings


def _strip_md_alt_text(text):
    findings = []
    # Markdown image alt text: ![alt](url) and ![alt][ref]
    md_img_re = re.compile(r"!\[([^\]]*)\](\()", re.S)
    pos = 0
    while True:
        match = md_img_re.search(text, pos)
        if not match:
            break
        alt = match.group(1)
        if not alt.strip():
            pos = match.end()
            continue
        # Find the closing ')' for inline image URL.
        close = text.find(")", match.end())
        if close == -1:
            pos = match.end()
            continue
        replacement = "![](" + text[match.end():close + 1]
        findings.append(_make_finding(
            "md_image_alt", text, match.start(), close + 1 - match.start(),
            "high", "stripped", True,
            "Markdown image alt text stripped (not visible in rendered page)",
            excerpt=alt[:80]))
        text = text[:match.start()] + replacement + text[close + 1:]
        pos = match.start() + len(replacement)
    alt_attr_re = re.compile(r"\balt\s*=\s*(\"([^\"]*)\"|'([^']*)')", re.I | re.S)
    pos = 0
    while True:
        match = alt_attr_re.search(text, pos)
        if not match:
            break
        alt = match.group(2) if match.group(2) is not None else match.group(3)
        if not alt.strip():
            pos = match.end()
            continue
        quote = match.group(1)[0]
        replacement = "alt=" + quote + quote
        findings.append(_make_finding(
            "html_alt", text, match.start(), match.end() - match.start(),
            "high", "stripped", True,
            "HTML alt attribute text stripped (not visible in rendered page)",
            excerpt=alt[:80]))
        text = text[:match.start()] + replacement + text[match.end():]
        pos = match.start() + len(replacement)
    return text, findings


def _scan_instruction_phrases(text, kind):
    findings = []
    for pattern in _INSTRUCTION_PATTERNS:
        for match in pattern.finditer(text):
            findings.append(_make_finding(
                "prompt_injection_phrase", text, match.start(),
                match.end() - match.start(), "medium", "flagged", False,
                "visible text contains instruction-like phrase; treat as untrusted data",
                excerpt=match.group(0)))
    return findings


def _kind(value):
    key = (value or "text").lower()
    if key not in _KIND_ALIASES:
        raise ValueError("Unsupported text kind: %r" % (value,))
    return _KIND_ALIASES[key]


@dataclass
class SanitizeResult:
    text: str
    findings: list = field(default_factory=list)
    kind: str = "text"
    quarantined: bool = False

    def to_dict(self):
        return {"text": self.text, "findings": self.findings,
                "kind": self.kind, "quarantined": self.quarantined}

    def __str__(self):
        return self.text


class TextQuarantine(ValueError):
    """Raised by :func:`guard_text` when hidden carriers are detected."""

    def __init__(self, result):
        self.result = result
        self.findings = result.findings
        summary = ", ".join(sorted({f["rule"] for f in result.findings
                                    if f.get("quarantine")}))
        super().__init__("Text quarantined: hidden content detected (%s). "
                         "Inspect the original and supply a checked transcription." % summary)


def sanitize_text(text, kind="text"):
    """Detect/strip hidden carriers and normalize controls, preserving visible text."""
    if not isinstance(text, str):
        raise TypeError("text must be str")
    kind = _kind(kind)
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    findings = []
    if kind == "tex":
        text, new = _strip_tex_comments(text)
        findings += new
        text, new = _strip_iffalse(text)
        findings += new
        text, new = _strip_comment_env(text)
        findings += new
        text, new = _strip_hidden_tex_colors(text)
        findings += new
        text, new = _strip_phantom(text)
        findings += new
        findings += _scan_tex_includes(text)
    elif kind == "md":
        text, new = _strip_md_html_comments(text)
        findings += new
        text, new = _strip_md_html_hidden_blocks(text)
        findings += new
        text, new = _strip_md_alt_text(text)
        findings += new
    text, new = normalize_unicode_controls(text)
    findings += new
    findings += _scan_instruction_phrases(text, kind)
    for finding in findings:
        finding["kind"] = kind
        if finding.get("quarantine"):
            # Never echo hidden carrier payloads into reports/logs.
            finding["excerpt"] = ""
    quarantined = any(f.get("quarantine") for f in findings)
    return SanitizeResult(text=text, findings=findings, kind=kind, quarantined=quarantined)


def scan_text(text, kind="text"):
    """Return structured findings without returning sanitized text."""
    return sanitize_text(text, kind).findings


def guard_text(text, kind="text"):
    """Sanitize and raise TextQuarantine on hidden carriers; else return clean text."""
    result = sanitize_text(text, kind)
    if result.quarantined:
        raise TextQuarantine(result)
    return result.text


def summarize_findings(findings):
    """Return a small JSON-serializable audit summary of findings."""
    by_rule = {}
    by_severity = {}
    quarantine_rules = []
    for finding in findings:
        rule = finding.get("rule", "unknown")
        severity = finding.get("severity", "unknown")
        by_rule[rule] = by_rule.get(rule, 0) + 1
        by_severity[severity] = by_severity.get(severity, 0) + 1
        if finding.get("quarantine") and rule not in quarantine_rules:
            quarantine_rules.append(rule)
    return {
        "count": len(findings),
        "quarantined": bool(quarantine_rules),
        "quarantine_rules": sorted(quarantine_rules),
        "by_rule": by_rule,
        "by_severity": by_severity,
    }


def _read_fd_bounded(fd, max_bytes):
    chunks = []
    total = 0
    while True:
        chunk = os.read(fd, min(65536, max_bytes - total + 1))
        if not chunk:
            break
        chunks.append(chunk)
        total += len(chunk)
        if total > max_bytes:
            raise ValueError("File exceeds size limit")
    return b"".join(chunks)


def read_regular_bytes(path, max_bytes=MAX_TEXT_BYTES, *, reject_hardlinks=True):
    """Open a regular file without following a final symlink and read it bounded."""
    flags = os.O_RDONLY | getattr(os, "O_CLOEXEC", 0) | getattr(os, "O_NONBLOCK", 0)
    flags |= getattr(os, "O_NOFOLLOW", 0)
    try:
        fd = os.open(os.fspath(path), flags)
    except OSError as exc:
        if exc.errno in (getattr(os, "ELOOP", 40),):
            raise ValueError("Refusing symlink input file") from exc
        raise
    try:
        import stat
        st = os.fstat(fd)
        if not stat.S_ISREG(st.st_mode):
            raise ValueError("Input must be a regular file (not FIFO, device or directory)")
        if reject_hardlinks and st.st_nlink > 1:
            raise ValueError("Refusing hard-linked input file")
        if st.st_size > max_bytes:
            raise ValueError("Input exceeds size limit")
        return _read_fd_bounded(fd, max_bytes)
    finally:
        os.close(fd)


def read_text_file(path, kind="text", max_bytes=MAX_TEXT_BYTES):
    """Safely read a bounded regular UTF-8 text manuscript (no symlink/FIFO)."""
    _kind(kind)
    data = read_regular_bytes(path, max_bytes)
    try:
        return data.decode("utf-8")
    except UnicodeDecodeError:
        return data.decode("utf-8", errors="replace")


def _open_relative_dir(root_fd, components):
    """Open nested directories component-wise from root_fd with O_NOFOLLOW."""
    fd = os.dup(root_fd)
    flags = os.O_RDONLY | getattr(os, "O_DIRECTORY", 0) | getattr(os, "O_CLOEXEC", 0)
    flags |= getattr(os, "O_NOFOLLOW", 0)
    try:
        for part in components:
            if part in ("", ".") or part == ".." or "/" in part or "\\" in part:
                raise ValueError("LaTeX include is outside the manuscript directory")
            try:
                next_fd = os.open(part, flags, dir_fd=fd)
            except OSError as exc:
                if exc.errno in (getattr(os, "ELOOP", 40), getattr(os, "ENOTDIR", 20)):
                    raise ValueError("LaTeX include is a symlink or not a regular file") from exc
                raise ValueError("LaTeX include could not be opened safely") from exc
            os.close(fd)
            fd = next_fd
        return fd
    except Exception:
        os.close(fd)
        raise


def _read_relative_tex(root_fd, components, max_file_bytes, remaining_total):
    if not components:
        raise ValueError("LaTeX include path is empty")
    parent_fd = _open_relative_dir(root_fd, components[:-1])
    flags = os.O_RDONLY | getattr(os, "O_CLOEXEC", 0) | getattr(os, "O_NOFOLLOW", 0)
    flags |= getattr(os, "O_NONBLOCK", 0)
    try:
        try:
            fd = os.open(components[-1], flags, dir_fd=parent_fd)
        except OSError as exc:
            if exc.errno in (getattr(os, "ELOOP", 40),):
                raise ValueError("LaTeX include is a symlink") from exc
            if exc.errno == getattr(os, "ENOENT", 2):
                raise FileNotFoundError("LaTeX include file not found") from exc
            raise ValueError("LaTeX include could not be opened safely") from exc
        try:
            import stat
            st = os.fstat(fd)
            if not stat.S_ISREG(st.st_mode):
                raise ValueError("LaTeX include must be a regular file")
            if st.st_nlink > 1:
                raise ValueError("Refusing hard-linked LaTeX include")
            if st.st_size > max_file_bytes or st.st_size > remaining_total + 1:
                raise ValueError("LaTeX include exceeds size limit")
            return _read_fd_bounded(fd, min(max_file_bytes, remaining_total))
        finally:
            os.close(fd)
    finally:
        os.close(parent_fd)


def resolve_tex_inputs(tex_path, *, max_depth=MAX_TEX_DEPTH,
                       max_files=MAX_TEX_FILES,
                       max_file_bytes=MAX_TEX_FILE_BYTES,
                       max_total_bytes=MAX_TEX_TOTAL_BYTES, missing=None):
    """Resolve \\\\input/\\\\include with fd-safe openat(2), caps and containment."""
    tex_path = os.fspath(tex_path)
    absolute = os.path.abspath(tex_path)
    basename = os.path.basename(absolute)
    if not basename:
        raise ValueError("Invalid TeX input path")
    try:
        if os.path.islink(absolute):
            raise ValueError("Refusing symlink TeX input file")
    except OSError as exc:
        raise ValueError("Cannot inspect TeX input file") from exc
    parent_dir = os.path.realpath(os.path.dirname(absolute))
    dir_flags = os.O_RDONLY | getattr(os, "O_DIRECTORY", 0) | getattr(os, "O_CLOEXEC", 0)
    try:
        root_fd = os.open(parent_dir, dir_flags)
    except OSError as exc:
        raise ValueError("Cannot open manuscript directory") from exc
    state = {"bytes": 0, "files": 0}
    stack = []

    def read_and_expand(components, depth):
        if depth > max_depth:
            raise ValueError("LaTeX include depth limit exceeded")
        if state["files"] >= max_files:
            raise ValueError("LaTeX include file-count limit exceeded")
        key = tuple(components)
        if key in stack:
            return ""  # circular include skipped
        remaining = max_total_bytes - state["bytes"]
        if remaining <= 0:
            raise ValueError("LaTeX include total size limit exceeded")
        data = _read_relative_tex(root_fd, components, max_file_bytes, remaining)
        state["bytes"] += len(data)
        state["files"] += 1
        text = data.decode("utf-8", errors="replace")
        base = tuple(components[:-1])
        stack.append(key)
        try:
            pieces = []
            cursor = 0
            for start, end, ref in _iter_tex_includes(text):
                try:
                    normalized = validate_tex_include_ref(ref)
                except ValueError as exc:
                    raise ValueError(str(exc)) from exc
                rel_parts = [p for p in normalized.split("/") if p]
                child = base + tuple(rel_parts)
                pieces.append(text[cursor:start])
                try:
                    pieces.append(read_and_expand(child, depth + 1))
                except FileNotFoundError:
                    if missing is not None:
                        missing.append(ref)
                    pieces.append("")
                cursor = end
            pieces.append(text[cursor:])
            return "".join(pieces)
        finally:
            stack.pop()

    try:
        return read_and_expand((basename,), 0)
    finally:
        os.close(root_fd)


def load_text(path, kind=None, max_bytes=MAX_TEXT_BYTES):
    """Safely read and sanitize one text manuscript; returns SanitizeResult."""
    ext = os.path.splitext(os.fspath(path))[1].lower()
    kind = kind or {".tex": "tex", ".md": "md", ".markdown": "md"}.get(ext, "text")
    text = read_text_file(path, kind, max_bytes)
    return sanitize_text(text, kind)
