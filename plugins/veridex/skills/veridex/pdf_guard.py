"""Isolated PDF decoding. Refuse the whole document on suspicious text."""
import base64
import ctypes
import errno
import json
from pathlib import Path
import re
import subprocess
import sys

LIMIT = 64 * 1024 * 1024
CONTROLS = re.compile(r"[\u200b\u202a-\u202e\u2066-\u2069\U000e0000-\U000e007f]")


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
        raise ValueError("PDF quarantined: suspicious text on page %d near %s. "
                         "Inspect the original and supply a checked transcription." %
                         (result["blocked"], result["bbox"]))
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


def suspicious(page):
    import pymupdf
    bounds = page.rect * page.derotation_matrix
    for span in page.get_texttrace():
        chars = span["chars"]
        if not chars:
            continue
        color = span["color"]
        if (span["type"] == 3 or span["opacity"] < .15 or span["size"] < 3
                or (len(color) in (1, 3) and min(color) >= .96)
                or any(CONTROLS.search(chr(c[0])) or
                       (not chr(c[0]).isspace() and not bounds.intersects(pymupdf.Rect(c[3])))
                       for c in chars)):
            return [round(x, 1) for x in span["bbox"]]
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
                bbox = suspicious(page)
                if bbox is not None:
                    output.write(json.dumps(dict(blocked=page.number + 1, bbox=bbox)).encode())
                    return
            if operation in ("text", "sorted"):
                value = [p.get_text(sort=operation == "sorted") for p in doc]
                if any(CONTROLS.search(t) for t in value):
                    raise ValueError
            elif operation == "layout":
                value = [p.get_text("dict", flags=pymupdf.TEXTFLAGS_TEXT)["blocks"] for p in doc]
            elif operation == "render":
                sheet = doc[number - 1]
                scale = min(2.5, 3200 / max(sheet.rect.width, sheet.rect.height))
                png = sheet.get_pixmap(matrix=pymupdf.Matrix(scale, scale), alpha=False).tobytes("png")
                value = base64.b64encode(png).decode()
            elif operation in ("science", "axes"):
                value = scientific._inspect_pages(doc, operation == "axes")
            else:
                raise ValueError
        payload = json.dumps(dict(value=value), allow_nan=False).encode()
        if len(payload) > LIMIT:
            raise ValueError
    except Exception:
        payload = b'{"error":true}'
    output.write(payload)
