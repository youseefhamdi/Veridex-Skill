"""Isolated PDF decoding with rendered-visibility admission checks.

The parser runs in a short-lived, seccomp-restricted child process.  Besides
checking PDF text styles, each page is rendered to a raster and extracted
glyphs/spans are checked against what is actually visible, including drawing
order occlusion, marked-content replacement text (/ActualText, /Alt, /E),
render modes, and Unicode format/control characters.
"""
import base64
import ctypes
import errno
import json
from pathlib import Path
import re
import subprocess
import sys
import unicodedata

LIMIT = 64 * 1024 * 1024
MIN_FONT_SIZE = 3.7
MIN_OPACITY = 0.30
# Contrast is measured as max per-channel difference inside the rendered span
# bbox (0..255).  A uniform/blank/occluded region has contrast 0; near-white
# 0.95 gray on white is only ~13 and must be rejected.
MIN_CONTRAST = 28
MIN_INK_PIXELS = 2
RENDER_MAX_SIDE = 1800.0
RENDER_MAX_SCALE = 1.5

# Explicit legacy controls kept for callers that imported CONTROLS.
CONTROLS = re.compile(
    r"[\u0000-\u0008\u000b\u000c\u000e-\u001f\u007f-\u009f"
    r"\u00ad\u061c\u180e\u200b-\u200f\u202a-\u202e\u2060-\u206f"
    r"\ufeff\ufff9-\ufffb\ufe00-\ufe0f\U000e0000-\U000e007f"
    r"\U000e0100-\U000e01ef]"
)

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
_REPLACEMENT_KEYS = re.compile(rb"/(?:ActualText|Alt|E)\s*(?=[\(<])")
_DRAWING_ACTIONS = {"fill-text", "stroke-text", "ignore-text"}
# Vector occluders are checked with get_drawings() opacity/seqno; bboxlog is
# used for images/shading where get_drawings has no opacity/z-order metadata.
_OCCLUDING_ACTIONS = ("fill-image", "fill-imgmask")


class PDFQuarantine(ValueError):
    """Structured quarantine exception raised by :func:`parse`."""

    def __init__(self, page, bbox, reason="suspicious_text", detail=None):
        self.page = int(page)
        self.bbox = list(bbox)
        self.reason = reason
        self.detail = detail or reason
        self.finding = {
            "kind": "pdf_quarantine",
            "page": self.page,
            "bbox": self.bbox,
            "reason": self.reason,
            "detail": self.detail,
        }
        super().__init__(
            "PDF quarantined: suspicious text on page %d near %s (%s). "
            "Inspect the original and supply a checked transcription." %
            (self.page, self.bbox, self.detail)
        )


def parse(data, operation="text", page=0):
    if not data or len(data) > LIMIT:
        raise ValueError("PDF must be nonempty and at most 64 MiB")
    if not sys.platform.startswith("linux"):
        raise ValueError("PDF isolation requires Linux and libseccomp. Use a checked text transcription.")
    import pymupdf
    # Explicit paths work for both source and nested zipimport installations.
    code = ("import sys; sys.path[:0]=sys.argv[1:3]; "
            "from pdf_guard import worker; worker(sys.argv[3],int(sys.argv[4]))")
    try:
        child = subprocess.run(
            [sys.executable, "-I", "-B", "-c", code, str(Path(__file__).resolve().parent),
             str(Path(pymupdf.__file__).resolve().parents[1]), operation, str(page)],
            input=data, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, cwd="/",
            env={"LANG": "C.UTF-8"}, timeout=45, check=True,
        )
        result = json.loads(child.stdout)
    except (OSError, subprocess.SubprocessError, ValueError) as exc:
        raise ValueError("Isolated PDF processing failed. Check Linux libseccomp and PDF limits.") from exc
    if "blocked" in result:
        raise PDFQuarantine(result["blocked"], result.get("bbox", [0, 0, 0, 0]),
                            result.get("reason", "suspicious_text"),
                            result.get("detail"))
    if "error" in result:
        raise ValueError("Provide a readable PDF with at least one page within the processing limits")
    return result["value"]


def restrict():
    """Install a default-deny syscall filter after loading trusted dependencies."""
    import resource
    resource.setrlimit(resource.RLIMIT_CPU, (30, 31))
    resource.setrlimit(resource.RLIMIT_AS, (1024**3, 1024**3))
    resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
    lib = ctypes.CDLL("libseccomp.so.2")
    ptr, uint = ctypes.c_void_p, ctypes.c_uint
    lib.seccomp_init.argtypes = [uint]
    lib.seccomp_init.restype = ptr
    lib.seccomp_syscall_resolve_name.argtypes = [ctypes.c_char_p]
    lib.seccomp_rule_add.argtypes = [ptr, uint, ctypes.c_int, uint]
    lib.seccomp_load.argtypes = lib.seccomp_release.argtypes = [ptr]
    ctx = lib.seccomp_init(0x50000 | errno.EPERM)
    if not ctx:
        raise RuntimeError("Cannot create PDF sandbox")
    allowed = """read write close fstat newfstatat lseek mmap mprotect munmap mremap
                 madvise brk futex clock_gettime gettimeofday getpid gettid getrandom
                 rt_sigaction rt_sigprocmask rt_sigreturn sigaltstack sched_yield
                 exit exit_group"""
    try:
        for name in allowed.split():
            number = lib.seccomp_syscall_resolve_name(name.encode())
            if number >= 0 and lib.seccomp_rule_add(ctx, 0x7fff0000, number, 0):
                raise RuntimeError("Cannot configure PDF sandbox")
        if lib.seccomp_load(ctx):
            raise RuntimeError("Cannot activate PDF sandbox")
    finally:
        lib.seccomp_release(ctx)


def _in_range(code, ranges):
    return any(lo <= code <= hi for lo, hi in ranges)


def _is_complex_or_emoji(ch):
    if not ch:
        return False
    code = ord(ch)
    return _in_range(code, _COMPLEX_RANGES) or _in_range(code, _EMOJI_RANGES)


def _is_emoji_base(ch):
    return bool(ch) and _in_range(ord(ch), _EMOJI_RANGES)


def _is_variation_selector(code):
    return 0xFE00 <= code <= 0xFE0F or 0xE0100 <= code <= 0xE01EF


def _forbidden_control_at(text, index):
    """Return True only for genuinely hidden format/control code points.

    Combining marks (Mn/Mc, including Arabic harakat) are allowed.  ZWJ/ZWNJ
    and emoji variation selectors are allowed in their legitimate complex
    script/emoji shaping contexts so real multilingual PDFs are not refused;
    the same code points in Latin/ASCII smuggling contexts are rejected.
    """
    ch = text[index]
    code = ord(ch)
    if ch in "\n\r\t":
        return False
    if code >= 0xE0000 and code <= 0xE007F:  # Unicode tag characters
        return True
    if code == 0x00AD:  # soft hyphen
        return True
    if 0x200B <= code <= 0x200F or 0x202A <= code <= 0x202E or 0x2060 <= code <= 0x206F:
        if code in (0x200C, 0x200D):
            prev_ch = text[index - 1] if index > 0 else ""
            next_ch = text[index + 1] if index + 1 < len(text) else ""
            return not (_is_complex_or_emoji(prev_ch) or _is_complex_or_emoji(next_ch))
        return True
    if _is_variation_selector(code):
        prev = text[index - 1] if index > 0 else ""
        while prev and _is_variation_selector(ord(prev)):
            index -= 1
            prev = text[index - 1] if index > 0 else ""
        return not _is_emoji_base(prev)
    if 0xFEFF <= code <= 0xFFFB or 0x061C == code or code == 0x180E:
        return True
    category = unicodedata.category(ch)
    if category in ("Cc", "Cf", "Cs", "Cn"):
        return True
    return False


def find_forbidden_control(text):
    """Return (index, code_point) of the first forbidden control or None."""
    for index, ch in enumerate(text):
        if _forbidden_control_at(text, index):
            return index, ord(ch)
    return None


def _normalize_stream(text):
    return "".join(ch for ch in unicodedata.normalize("NFKC", text) if not ch.isspace())


def _counter(text):
    counts = {}
    for ch in text:
        counts[ch] = counts.get(ch, 0) + 1
    return counts


def _stream_mismatch(trace_text, extracted_text):
    """True when extraction contains visible-text characters absent from trace.

    Multiset comparison tolerates bidi reordering, ligature normalization and
    line wrapping, while catching Tr 7 (no trace), /ActualText replacement and
    ToUnicode substitution.  Characters present only in the trace (clipped
    text) are still caught by the per-span rendered visibility check.
    """
    trace_chars = _counter(_normalize_stream(trace_text))
    extracted_chars = _counter(_normalize_stream(extracted_text))
    return any(count > trace_chars.get(ch, 0) for ch, count in extracted_chars.items())


def _page_bbox(page):
    return [0.0, 0.0, round(float(page.rect.width), 1), round(float(page.rect.height), 1)]


def _transform_bbox(bbox, matrix):
    rect = bbox if hasattr(bbox, "x0") else __import__("pymupdf").Rect(bbox)
    points = [__import__("pymupdf").Point(x, y) * matrix
              for x in (rect.x0, rect.x1) for y in (rect.y0, rect.y1)]
    return (min(p.x for p in points), min(p.y for p in points),
            max(p.x for p in points), max(p.y for p in points))


def _render_pixmap(page):
    import pymupdf
    width, height = float(page.rect.width), float(page.rect.height)
    if width <= 0 or height <= 0:
        return None
    scale = min(RENDER_MAX_SCALE, RENDER_MAX_SIDE / max(width, height))
    if scale <= 0:
        return None
    return page.get_pixmap(matrix=pymupdf.Matrix(scale, scale), alpha=False, annots=True)


def _rendered_contrast(pix, page, bbox):
    """Return (contrast, ink_pixels) inside a span bbox on the page raster."""
    px0, py0, px1, py1 = _transform_bbox(bbox, page.rotation_matrix)
    sx = pix.width / float(page.rect.width)
    sy = pix.height / float(page.rect.height)
    x0 = max(0, int(px0 * sx) - 1)
    y0 = max(0, int(py0 * sy) - 1)
    x1 = min(pix.width, int(px1 * sx) + 2)
    y1 = min(pix.height, int(py1 * sy) + 2)
    if x1 <= x0 or y1 <= y0:
        return 0, 0
    samples = pix.samples
    n = pix.n
    stride = getattr(pix, "stride", pix.width * n)
    if n < 3:
        return 0, 0
    lo = [255, 255, 255]
    hi = [0, 0, 0]
    buckets = {}
    for y in range(y0, y1):
        base = y * stride
        for x in range(x0, x1):
            pos = base + x * n
            r, g, b = samples[pos], samples[pos + 1], samples[pos + 2]
            if r < lo[0]: lo[0] = r
            if r > hi[0]: hi[0] = r
            if g < lo[1]: lo[1] = g
            if g > hi[1]: hi[1] = g
            if b < lo[2]: lo[2] = b
            if b > hi[2]: hi[2] = b
            key = ((r >> 4) << 8) | ((g >> 4) << 4) | (b >> 4)
            buckets[key] = buckets.get(key, 0) + 1
    contrast = max(hi[i] - lo[i] for i in range(3))
    if not buckets:
        return contrast, 0
    mode = max(buckets, key=buckets.get)
    bg = (((mode >> 8) & 15) * 16 + 8, ((mode >> 4) & 15) * 16 + 8, (mode & 15) * 16 + 8)
    ink = 0
    for y in range(y0, y1):
        base = y * stride
        for x in range(x0, x1):
            pos = base + x * n
            if (abs(samples[pos] - bg[0]) > 24 or
                    abs(samples[pos + 1] - bg[1]) > 24 or
                    abs(samples[pos + 2] - bg[2]) > 24):
                ink += 1
    return contrast, ink


def _overlaps_page(bbox, page):
    import pymupdf
    bounds = page.rect * page.derotation_matrix
    rect = pymupdf.Rect(bbox)
    # Tolerate antialiasing/rounding at page borders.
    return bounds.intersects(pymupdf.Rect(rect.x0 - 0.5, rect.y0 - 0.5,
                                          rect.x1 + 0.5, rect.y1 + 0.5))


def _is_combining(ch):
    return bool(ch) and (unicodedata.combining(ch) or unicodedata.category(ch) in ("Mn", "Mc"))


def _bbox_area(rect):
    return max(0.0, rect.width) * max(0.0, rect.height)


def _drawing_occludes(span, drawings):
    import pymupdf
    span_rect = pymupdf.Rect(span["bbox"])
    span_area = _bbox_area(span_rect)
    if span_area <= 0:
        return False
    seq = span.get("seqno")
    for drawing in drawings:
        dseq = drawing.get("seqno")
        if seq is None or dseq is None or dseq <= seq:
            continue
        fill = drawing.get("fill")
        opacity = drawing.get("fill_opacity", 1.0)
        if fill is None or fill is False:
            continue
        if opacity is not None and float(opacity) < 0.5:
            continue
        rect = pymupdf.Rect(drawing.get("rect", (0, 0, 0, 0)))
        inter = rect & span_rect
        if not inter.is_empty:
            ratio = _bbox_area(inter) / span_area
            if ratio >= 0.6:
                return True
    return False


def _later_cover_in_bboxlog(span, bboxlog, page=None):
    """Detect a later filled path/image covering a text span (draw order)."""
    import pymupdf
    span_rect = pymupdf.Rect(span["bbox"])
    span_area = _bbox_area(span_rect)
    if span_area <= 0 or not bboxlog:
        return False
    page_rect = page.rect if page is not None else None

    def sane(rect):
        # Shading patterns can report sentinel/off-page bounds; ignore those
        # and rely on rendered contrast for their actual effect.
        if rect.width <= 0 or rect.height <= 0:
            return False
        if page_rect is not None:
            if (rect.width > page_rect.width * 2 or rect.height > page_rect.height * 2
                    or not rect.intersects(page_rect)):
                return False
        return True

    matches = []
    for idx, (action, raw_bbox) in enumerate(bboxlog):
        if action not in _DRAWING_ACTIONS:
            continue
        rect = pymupdf.Rect(raw_bbox)
        inter = rect & span_rect
        if inter.is_empty:
            continue
        if _bbox_area(inter) / span_area >= 0.5:
            matches.append(idx)
    for idx in matches:
        for action, raw_bbox in bboxlog[idx + 1:]:
            if action not in _OCCLUDING_ACTIONS:
                continue
            rect = pymupdf.Rect(raw_bbox)
            if not sane(rect):
                continue
            inter = rect & span_rect
            if not inter.is_empty and _bbox_area(inter) / span_area >= 0.6:
                return True
    return False


def inspect_page(page):
    """Return a structured issue dict for a page, or None if admissible."""
    import pymupdf
    issue = lambda reason, detail, bbox: dict(
        reason=reason, detail=detail, bbox=[round(float(x), 1) for x in bbox])

    # Marked-content replacement strings can make extracted text differ from
    # visible glyphs (F-04).  Scan page content streams before extraction.
    try:
        content = page.read_contents() or b""
    except Exception:
        content = b""
    if _REPLACEMENT_KEYS.search(content):
        return issue("actual_text", "marked content replacement text (/ActualText or /Alt)",
                     _page_bbox(page))

    spans = list(page.get_texttrace())
    extracted = page.get_text("text")
    trace_text = "".join(chr(c[0]) for span in spans for c in span.get("chars", [])
                         if 0 <= c[0] <= 0x10FFFF)
    if any(not (0 <= c[0] <= 0x10FFFF) for span in spans for c in span.get("chars", [])):
        return issue("invalid_glyph", "invalid Unicode glyph mapping", _page_bbox(page))

    for label, text in (("extracted", extracted), ("trace", trace_text)):
        found = find_forbidden_control(text)
        if found:
            index, code = found
            # Locate the nearest span for a useful bbox.
            bbox = _page_bbox(page)
            if label == "trace":
                offset = 0
                for span in spans:
                    span_text = "".join(chr(c[0]) for c in span.get("chars", []))
                    if offset <= index < offset + len(span_text):
                        bbox = span["bbox"]
                        break
                    offset += len(span_text)
            return issue("forbidden_control",
                         "hidden Unicode control U+%04X in %s text" % (code, label), bbox)

    if _stream_mismatch(trace_text, extracted):
        return issue("extraction_mismatch",
                     "extracted text does not match visible glyph trace", _page_bbox(page))

    nonempty_spans = [span for span in spans
                      if "".join(chr(c[0]) for c in span.get("chars", [])).strip()]
    if not nonempty_spans:
        if extracted.strip():
            return issue("extraction_mismatch",
                         "text extracted without visible glyph trace", _page_bbox(page))
        return None

    pix = None
    drawings = None
    bboxlog = None
    for span in nonempty_spans:
        span_text = "".join(chr(c[0]) for c in span.get("chars", []))
        bbox = span["bbox"]
        if span.get("type") not in (0, 1):
            return issue("render_mode", "invisible/clip-only text render mode", bbox)
        if float(span.get("opacity", 1.0)) < MIN_OPACITY:
            return issue("opacity", "text opacity below visibility threshold", bbox)
        if float(span.get("size", 0.0)) < MIN_FONT_SIZE:
            return issue("tiny_text", "text size below readability threshold", bbox)

        for char in span.get("chars", []):
            code = char[0]
            ch = chr(code)
            rect = pymupdf.Rect(char[3])
            if ch.isspace() or _is_combining(ch):
                continue
            if rect.width <= 0.01 or rect.height <= 0.01:
                continue  # zero-advance/combining glyph: use containing span bbox
            if not _overlaps_page(rect, page):
                return issue("off_page", "text glyph outside the visible page area", bbox)

        span_rect = pymupdf.Rect(bbox)
        if _bbox_area(span_rect) <= 0.01:
            # A zero-area span containing only join controls/combining marks is
            # checked by the control policy and containing span above.
            if all((not chr(c[0]).strip()) or _is_combining(chr(c[0]))
                   or unicodedata.category(chr(c[0])) in ("Cf", "Cc")
                   for c in span.get("chars", [])):
                continue
            return issue("invisible_or_occluded", "zero-area text span", bbox)

        if drawings is None:
            drawings = page.get_drawings()
        if _drawing_occludes(span, drawings):
            return issue("occluding_drawing", "opaque drawing painted over text", bbox)

        if bboxlog is None:
            try:
                bboxlog = page.get_bboxlog()
            except Exception:
                bboxlog = []
        if _later_cover_in_bboxlog(span, bboxlog, page):
            return issue("occluding_drawing", "later filled image/shading covers text", bbox)

        if pix is None:
            pix = _render_pixmap(page)
        if pix is not None:
            contrast, ink = _rendered_contrast(pix, page, bbox)
            if contrast < MIN_CONTRAST or ink < MIN_INK_PIXELS:
                return issue("invisible_or_occluded",
                             "text span has insufficient rendered contrast (hidden, same-color, or occluded)",
                             bbox)
    return None


def suspicious(page):
    """Backward-compatible wrapper returning an offending bbox or None."""
    issue = inspect_page(page)
    return issue["bbox"] if issue else None


def _scan_output_controls(value):
    if isinstance(value, str):
        return find_forbidden_control(value)
    if isinstance(value, list):
        for item in value:
            found = _scan_output_controls(item)
            if found:
                return found
    elif isinstance(value, tuple):
        for item in value:
            found = _scan_output_controls(item)
            if found:
                return found
    elif isinstance(value, dict):
        for key, item in value.items():
            if isinstance(key, str):
                found = find_forbidden_control(key)
                if found:
                    return found
            found = _scan_output_controls(item)
            if found:
                return found
    return None


def worker(operation, number):
    import pymupdf
    import inspect
    import scientific
    import encodings.utf_16_be
    import encodings.latin_1
    import encodings.unicode_escape
    import encodings.raw_unicode_escape
    import os
    # Keep library diagnostics out of the structured response.
    output = os.fdopen(os.dup(1), "wb")
    os.dup2(2, 1)
    restrict()
    try:
        data = sys.stdin.buffer.read(LIMIT + 1)
        with pymupdf.open(stream=data, filetype="pdf") as doc:
            if doc.needs_pass or not 1 <= len(doc) <= 1000:
                raise ValueError
            for page in doc:
                issue = inspect_page(page)
                if issue is not None:
                    output.write(json.dumps(dict(
                        blocked=page.number + 1, bbox=issue["bbox"],
                        reason=issue["reason"], detail=issue["detail"])).encode())
                    return
            if operation in ("text", "sorted"):
                value = [p.get_text(sort=operation == "sorted") for p in doc]
            elif operation == "layout":
                value = [p.get_text("dict", flags=pymupdf.TEXTFLAGS_TEXT)["blocks"] for p in doc]
            elif operation == "render":
                sheet = doc[number - 1]
                scale = min(2.5, 3200 / max(sheet.rect.width, sheet.rect.height))
                png = sheet.get_pixmap(matrix=pymupdf.Matrix(scale, scale), alpha=False).tobytes("png")
                value = base64.b64encode(png).decode()
            elif operation == "crop_layout":
                sheet = doc[number - 1]
                prose = [list(block[:4]) for block in sheet.get_text("blocks")
                         if len(block) > 4 and str(block[4]).strip()]
                graphics = [list(item["bbox"]) for item in sheet.get_image_info()]
                graphics.extend(list(rect) for rect in sheet.cluster_drawings()
                                if rect.width > 2 and rect.height > 2)
                value = dict(width=float(sheet.rect.width), height=float(sheet.rect.height),
                             prose_rects=prose, had_graphics=bool(graphics))
            elif operation in ("science", "axes"):
                value = scientific._inspect_pages(doc, operation == "axes")
            else:
                raise ValueError
            if operation != "render" and _scan_output_controls(value):
                output.write(json.dumps(dict(
                    blocked=1, bbox=[0.0, 0.0, 0.0, 0.0],
                    reason="forbidden_control",
                    detail="forbidden Unicode control in extracted output")).encode())
                return
        payload = json.dumps(dict(value=value), allow_nan=False).encode()
        if len(payload) > LIMIT:
            raise ValueError
    except Exception:
        payload = b'{"error":true}'
    output.write(payload)
