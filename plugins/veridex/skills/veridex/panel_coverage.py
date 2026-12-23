import unicodedata


def _normalize(panel_id):
    if not isinstance(panel_id, str):
        raise ValueError("panel IDs must be strings")
    key = " ".join(unicodedata.normalize("NFKC", panel_id).casefold().split())
    if not key:
        raise ValueError("panel IDs must not be blank")
    return key


def panel_gaps(expected, observed):
    if not isinstance(expected, list):
        raise ValueError("expected must be a list")
    expected_ids = []
    seen = set()
    for panel_id in expected:
        key = _normalize(panel_id)
        if key in seen:
            raise ValueError("expected contains normalized duplicates")
        seen.add(key)
        expected_ids.append((key, panel_id))
    if isinstance(observed, (str, bytes, bytearray)):
        raise ValueError("observed must be an iterable, not a string")
    try:
        observed_iter = iter(observed)
    except TypeError as exc:
        raise ValueError("observed must be an iterable of strings") from exc
    observed_keys = set()
    for panel_id in observed_iter:
        observed_keys.add(_normalize(panel_id))
    return [panel_id for key, panel_id in expected_ids if key not in observed_keys]
