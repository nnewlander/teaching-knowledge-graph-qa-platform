class AliasService:
    """Normalize entity aliases with seed alias table."""

    def __init__(self, alias_rows: list[dict[str, str]] | None = None) -> None:
        self.alias_map: dict[str, str] = {}
        if alias_rows:
            self._build_map(alias_rows)

    def _build_map(self, alias_rows: list[dict[str, str]]) -> None:
        for row in alias_rows:
            raw_alias = (row.get("alias") or row.get("alias_name") or row.get("src") or "").strip()
            canonical = (row.get("canonical") or row.get("canonical_name") or row.get("dst") or "").strip()
            if raw_alias and canonical:
                self.alias_map[raw_alias.lower()] = canonical

    def normalize(self, value: str) -> str:
        return self.alias_map.get(value.strip().lower(), value.strip())

    def normalize_entity(self, entity_type: str, value: str) -> str:
        _ = entity_type
        return self.normalize(value)
