"""Crop quality checks for page-aligned rectangles."""
from numbers import Real


def _is_int(value) -> bool:
    return isinstance(value, int) and not isinstance(value, bool)


def _is_number(value) -> bool:
    return isinstance(value, Real) and not isinstance(value, bool)


def _rect_overlap(a, b):
    left = max(a[0], b[0])
    top = max(a[1], b[1])
    right = min(a[2], b[2])
    bottom = min(a[3], b[3])
    if right <= left or bottom <= top:
        return 0.0
    return float((right - left) * (bottom - top))


def assess_crop(box, width, height, *, prose_rects=None, band_width=None,
                had_graphics=None) -> list[str]:
    """Return crop flags in stable order.

    Existing geometry flags are always checked. Layout-dependent flags
    (prose_overlap, spans_column, no_graphics, large_crop) are appended only
    when corresponding layout information is supplied.
    """
    if not (_is_int(width) and _is_int(height) and width > 0 and height > 0):
        raise ValueError("width and height must be positive non-bool integers")
    if not isinstance(box, (list, tuple)) or len(box) != 4:
        raise ValueError("box must be a list or tuple of four coordinates")
    if not all(_is_int(value) for value in box):
        raise ValueError("box coordinates must be non-bool integers")
    left, top, right, bottom = box
    if not (0 <= left < right <= width and 0 <= top < bottom <= height):
        raise ValueError("box must lie inside the page with positive area")

    crop_width = right - left
    crop_height = bottom - top
    crop_area = crop_width * crop_height
    page_area = width * height
    flags = []
    if crop_area * 10 >= page_area * 9:
        flags.append("near_full_page")
    if crop_width < 32 or crop_height < 32:
        flags.append("tiny_crop")
    if left == 0 or top == 0 or right == width or bottom == height:
        flags.append("touches_edge")

    layout_supplied = prose_rects is not None or band_width is not None or had_graphics is not None
    if not layout_supplied:
        return flags
    if prose_rects is not None:
        if not isinstance(prose_rects, (list, tuple)):
            raise ValueError("prose_rects must be a list of rectangles")
        total = overlap = 0.0
        for rect in prose_rects:
            if (not isinstance(rect, (list, tuple)) or len(rect) != 4
                    or not all(_is_number(v) for v in rect) or rect[2] <= rect[0] or rect[3] <= rect[1]):
                raise ValueError("prose_rects must contain valid rectangles")
            total += float((rect[2] - rect[0]) * (rect[3] - rect[1]))
            overlap += _rect_overlap(box, rect)
        if total > 0 and overlap / total > 0.05:
            flags.append("prose_overlap")
    if band_width is not None:
        if not _is_number(band_width) or band_width <= 0:
            raise ValueError("band_width must be a positive number")
        if crop_width > 1.25 * float(band_width):
            flags.append("spans_column")
    if had_graphics is not None:
        if not isinstance(had_graphics, bool):
            raise ValueError("had_graphics must be a boolean")
        if not had_graphics:
            flags.append("no_graphics")
    if "near_full_page" not in flags and crop_area * 100 >= page_area * 72:
        flags.append("large_crop")
    return flags
