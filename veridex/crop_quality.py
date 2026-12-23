"""Crop quality checks for page-aligned rectangles."""


def _is_int(value) -> bool:
    return isinstance(value, int) and not isinstance(value, bool)


def assess_crop(box, width, height) -> list[str]:
    """Return crop flags in stable order: near_full_page, tiny_crop, touches_edge."""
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
    return flags
