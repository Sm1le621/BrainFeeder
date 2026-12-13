"""QObject bridges between QML and the service layer."""

from __future__ import annotations

import logging
from pathlib import Path

from PySide6.QtCore import QUrl

log = logging.getLogger("brainfeeder")


def url_to_path(url: str | QUrl) -> Path:
    qurl = url if isinstance(url, QUrl) else QUrl(url)
    return Path(qurl.toLocalFile() if qurl.isLocalFile() else str(url))
