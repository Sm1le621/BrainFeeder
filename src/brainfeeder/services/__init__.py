"""Business logic. Must not import Qt."""


class ServiceError(Exception):
    """Error with a stable machine-readable code; the UI maps codes to translated text."""

    def __init__(self, code: str, detail: str = "") -> None:
        super().__init__(f"{code}: {detail}" if detail else code)
        self.code = code
        self.detail = detail
