def _validate_text(value: object) -> None:
    if not isinstance(value, str) or not value.strip():
        raise ValueError("IDs and versions must be non-blank strings")


def _validate_links(links: object) -> None:
    if not isinstance(links, dict):
        raise ValueError("links must be a dict")
    for issue_id, assets in links.items():
        _validate_text(issue_id)
        if not isinstance(assets, dict):
            raise ValueError("each issue must map to an asset dict")
        for asset_id, version in assets.items():
            _validate_text(asset_id)
            _validate_text(version)


def changed_links(
    before: dict[str, dict[str, str]], after: dict[str, dict[str, str]]
) -> list[str]:
    _validate_links(before)
    _validate_links(after)
    return sorted(
        issue_id
        for issue_id in before.keys() | after.keys()
        if before.get(issue_id, {}) != after.get(issue_id, {})
    )
