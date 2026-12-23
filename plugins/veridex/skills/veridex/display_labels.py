"""Collision-free display labels."""
import unicodedata

def _key(label: str) -> str:
    return " ".join(unicodedata.normalize("NFKC", label).split()).casefold()

def unique_labels(labels) -> list[str]:
    items = list(labels)
    keys = []
    for label in items:
        if not isinstance(label, str):
            raise TypeError("label must be a string")
        key = _key(label)
        if not key:
            raise ValueError("label must not be empty")
        keys.append(key)
    reserved = set(keys)
    counts, result = {}, []
    for label, key in zip(items, keys):
        if key not in counts:
            counts[key] = 1
            result.append(label)
            continue
        number = counts[key]
        while True:
            number += 1
            candidate = f"{label} [{number}]"
            ckey = _key(candidate)
            if ckey not in reserved:
                break
        counts[key] = number
        reserved.add(ckey)
        result.append(candidate)
    return result
