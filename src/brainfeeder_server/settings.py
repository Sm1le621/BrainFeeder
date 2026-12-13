"""Server settings from environment variables (see docker-compose.yml)."""

from __future__ import annotations

import os

MAX_UPLOAD_MB = int(os.environ.get("BRAINFEEDER_MAX_UPLOAD_MB", "50"))
MAX_UPLOAD_BYTES = MAX_UPLOAD_MB * 1024 * 1024
