"""Sandbox for web content we don't trust: simulations (and later formula rendering).

Pages are served only from folders mounted here, at bfsim://<host>/<path>; each host is its own
origin. Nothing else is reachable, in several independent layers:

1. Content-Security-Policy header on every response: scripts, styles and fetch() only from the
   page's own origin; no other sims, no http(s), ws(s) or file://.
2. A request interceptor on the profile blocks every scheme except bfsim:, data: and blob:.
3. Chromium flags: all network traffic goes to a dead proxy (localhost included, so a page can't
   reach Ollama or the API server), and WebRTC may not open direct UDP connections.
4. SandboxedWebView.qml: no new windows, permissions, file or JS dialogs, downloads or navigation
   away from the page's own host.
5. The profile is off-the-record (nothing is stored between runs), and no bridge of the app is
   exposed to the page.

The flags apply to every WebEngine page of the process — fine, because the app uses WebEngine only
for sandboxed content. prepare() must run before QGuiApplication is created.
"""

from __future__ import annotations

import mimetypes
import os
import re
from pathlib import Path

from PySide6.QtCore import QBuffer, QByteArray, QIODevice, QObject, Property, QUrl, Slot
from PySide6.QtWebEngineCore import (
    QWebEngineUrlRequestInfo,
    QWebEngineUrlRequestInterceptor,
    QWebEngineUrlRequestJob,
    QWebEngineUrlScheme,
    QWebEngineUrlSchemeHandler,
)

from brainfeeder import config
from brainfeeder.bridge import log

SCHEME = "bfsim"
ALLOWED_SCHEMES = frozenset({SCHEME, "data", "blob"})
CSP = (
    "default-src 'self' 'unsafe-inline' 'unsafe-eval' data: blob:; "
    "connect-src 'self'; object-src 'none'; base-uri 'none'; form-action 'none'; frame-ancestors 'self'"
)
CHROMIUM_FLAGS = (
    "--proxy-server=127.0.0.1:9",            # nothing listens there: any network request fails
    "--proxy-bypass-list=<-loopback>",       # ...including requests to localhost
    "--webrtc-ip-handling-policy=disable_non_proxied_udp",
)
LIB_PREFIX = "/_bf/"  # shared files (the simulation SDK) every mounted host gets at its own origin
HOST_RE = re.compile(r"^[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?$")
MAX_FILE_BYTES = 64 * 1024 * 1024
_MIME = {
    ".html": "text/html", ".htm": "text/html", ".js": "text/javascript", ".mjs": "text/javascript",
    ".css": "text/css", ".json": "application/json", ".svg": "image/svg+xml", ".png": "image/png",
    ".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".webp": "image/webp", ".gif": "image/gif",
    ".wasm": "application/wasm", ".glb": "model/gltf-binary", ".gltf": "model/gltf+json",
    ".mp3": "audio/mpeg", ".wav": "audio/wav", ".ogg": "audio/ogg", ".txt": "text/plain",
}

_prepared = False


def chromium_flags(existing: str = "") -> str:
    """Our flags appended to whatever the user already put into QTWEBENGINE_CHROMIUM_FLAGS."""
    parts = existing.split()
    parts += [f for f in CHROMIUM_FLAGS if f not in parts]
    return " ".join(parts)


def prepare() -> None:
    """Register the bfsim: scheme and initialise Qt WebEngine. Call before QGuiApplication()."""
    global _prepared
    if _prepared:
        return
    from PySide6.QtWebEngineQuick import QtWebEngineQuick

    os.environ["QTWEBENGINE_CHROMIUM_FLAGS"] = chromium_flags(os.environ.get("QTWEBENGINE_CHROMIUM_FLAGS", ""))
    scheme = QWebEngineUrlScheme(SCHEME.encode())
    scheme.setSyntax(QWebEngineUrlScheme.Syntax.Host)
    # Secure context like https; fetch() works for the page's own files. No local/file access.
    scheme.setFlags(
        QWebEngineUrlScheme.Flag.SecureScheme
        | QWebEngineUrlScheme.Flag.FetchApiAllowed
        | QWebEngineUrlScheme.Flag.CorsEnabled
    )
    QWebEngineUrlScheme.registerScheme(scheme)
    QtWebEngineQuick.initialize()
    _prepared = True


def is_allowed_request(url: QUrl) -> bool:
    return url.scheme().lower() in ALLOWED_SCHEMES


def is_allowed_navigation(url: QUrl, page: QUrl) -> bool:
    """Main-frame navigation may only stay on the page's own bfsim host."""
    return url.scheme().lower() == SCHEME and url.host().lower() == page.host().lower()


def resolve_file(root: Path, url_path: str) -> Path | None:
    """File under `root` for a URL path, or None if it is missing or escapes the folder."""
    relative = url_path.replace("\\", "/").lstrip("/")
    if not relative or relative.endswith("/"):
        relative += "index.html"
    if any(part in ("..", "") for part in relative.split("/")) or ":" in relative:
        return None
    base = root.resolve()
    target = (base / relative).resolve()
    if not target.is_relative_to(base) or not target.is_file():
        return None
    return target


def mime_type(path: Path) -> str:
    return _MIME.get(path.suffix.lower()) or mimetypes.guess_type(path.name)[0] or "application/octet-stream"


class SchemeHandler(QWebEngineUrlSchemeHandler):
    """Serves bfsim://<host>/<path> from the folder mounted for <host>."""

    def __init__(self, parent: QObject | None = None, lib_root: Path | None = None) -> None:
        super().__init__(parent)
        self.roots: dict[str, Path] = {}
        self.lib_root = lib_root

    def locate(self, host: str, url_path: str) -> Path | None:
        """The file for bfsim://<host><url_path>: /_bf/... from the shared folder, the rest from the host's."""
        root = self.roots.get(host.lower())
        if root is None:
            return None
        if url_path.startswith(LIB_PREFIX):
            return resolve_file(self.lib_root, url_path[len(LIB_PREFIX):]) if self.lib_root else None
        return resolve_file(root, url_path)

    def requestStarted(self, job: QWebEngineUrlRequestJob) -> None:  # noqa: N802 (Qt override)
        if job.requestMethod().data().upper() != b"GET":
            job.fail(QWebEngineUrlRequestJob.Error.RequestDenied)
            return
        url = job.requestUrl()
        path = self.locate(url.host(), url.path())
        if path is None:
            job.fail(QWebEngineUrlRequestJob.Error.UrlNotFound)
            return
        try:
            if path.stat().st_size > MAX_FILE_BYTES:
                raise OSError("file too large")
            data = path.read_bytes()
        except OSError as exc:
            log.warning("sandbox: cannot serve %s: %s", path.name, exc)
            job.fail(QWebEngineUrlRequestJob.Error.RequestFailed)
            return
        buffer = QBuffer(job)  # deleted together with the job
        buffer.setData(QByteArray(data))
        buffer.open(QIODevice.OpenModeFlag.ReadOnly)
        # PySide6 maps the QMultiMap value to a list: one header value per list item.
        job.setAdditionalResponseHeaders({
            QByteArray(b"Content-Security-Policy"): [QByteArray(CSP.encode())],
            QByteArray(b"X-Content-Type-Options"): [QByteArray(b"nosniff")],
            QByteArray(b"Cache-Control"): [QByteArray(b"no-store")],
        })
        job.reply(QByteArray(mime_type(path).encode()), buffer)


class RequestInterceptor(QWebEngineUrlRequestInterceptor):
    def interceptRequest(self, info: QWebEngineUrlRequestInfo) -> None:  # noqa: N802 (Qt override)
        url = info.requestUrl()
        if not is_allowed_request(url):
            log.warning("sandbox: blocked %s request to %s://%s", info.resourceType().name, url.scheme(), url.host())
            info.block(True)


class WebSandbox(QObject):
    """The off-the-record profile every SandboxedWebView uses, plus the mounted folders."""

    def __init__(self, parent: QObject | None = None) -> None:
        super().__init__(parent)
        from PySide6.QtWebEngineQuick import QQuickWebEngineProfile

        if not _prepared:
            raise RuntimeError("web_sandbox.prepare() must run before QGuiApplication is created")
        self._profile = QQuickWebEngineProfile(self)  # no storage name: off-the-record
        self._handler = SchemeHandler(self, config.SIM_LIB_DIR)
        self._interceptor = RequestInterceptor(self)
        self._profile.installUrlSchemeHandler(QByteArray(SCHEME.encode()), self._handler)
        self._profile.setUrlRequestInterceptor(self._interceptor)
        self._profile.setHttpCacheType(QQuickWebEngineProfile.HttpCacheType.MemoryHttpCache)
        self._profile.setPersistentCookiesPolicy(QQuickWebEngineProfile.PersistentCookiesPolicy.NoPersistentCookies)
        self._profile.downloadRequested.connect(lambda download: download.cancel())

    profile = Property(QObject, lambda self: self._profile, constant=True)

    def mount(self, host: str, folder: Path) -> QUrl:
        """Serve `folder` at bfsim://<host>/ and return the URL of its index.html."""
        host = host.lower()
        if not HOST_RE.match(host):
            raise ValueError(f"invalid sandbox host: {host!r}")
        self._handler.roots[host] = Path(folder)
        return QUrl(f"{SCHEME}://{host}/index.html")

    def unmount(self, host: str) -> None:
        self._handler.roots.pop(host.lower(), None)

    @Slot(QUrl, QUrl, result=bool)
    def isAllowedNavigation(self, url: QUrl, page: QUrl) -> bool:  # noqa: N802 (QML API)
        return is_allowed_navigation(url, page)
