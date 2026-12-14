from __future__ import annotations

from pathlib import Path

import pytest
from PySide6.QtCore import QUrl

from brainfeeder.bridge import web_sandbox, web_selftest
from brainfeeder.bridge.web_sandbox import (
    RequestInterceptor,
    WebSandbox,
    chromium_flags,
    is_allowed_navigation,
    is_allowed_request,
    mime_type,
    resolve_file,
)


@pytest.fixture
def site(tmp_path):
    root = tmp_path / "site"
    (root / "assets").mkdir(parents=True)
    (root / "index.html").write_text("<p>hi</p>", encoding="utf-8")
    (root / "assets" / "app.js").write_text("1", encoding="utf-8")
    (tmp_path / "secret.txt").write_text("secret", encoding="utf-8")
    return root


def test_resolve_file_serves_files_inside_the_folder(site):
    assert resolve_file(site, "/index.html") == (site / "index.html").resolve()
    assert resolve_file(site, "/") == (site / "index.html").resolve()
    assert resolve_file(site, "/assets/app.js") == (site / "assets" / "app.js").resolve()


@pytest.mark.parametrize("path", [
    "/../secret.txt", "/assets/../../secret.txt", "/..\\secret.txt", "//secret.txt",
    "/C:/Windows/win.ini", "/index.html:stream", "/missing.html", "/assets",
])
def test_resolve_file_refuses_escapes_and_missing_files(site, path):
    assert resolve_file(site, path) is None


def test_resolve_file_refuses_symlinks_out_of_the_folder(site, tmp_path):
    link = site / "link.txt"
    try:
        link.symlink_to(tmp_path / "secret.txt")
    except OSError:
        pytest.skip("creating symlinks needs extra rights on this system")
    assert resolve_file(site, "/link.txt") is None


def test_mime_types():
    assert mime_type(Path("a.js")) == "text/javascript"
    assert mime_type(Path("model.glb")) == "model/gltf-binary"
    assert mime_type(Path("blob.unknownext")) == "application/octet-stream"


def test_only_sandbox_schemes_are_requested():
    assert is_allowed_request(QUrl("bfsim://moon/index.html"))
    assert is_allowed_request(QUrl("data:text/plain,hi"))
    for url in ("https://example.com", "http://127.0.0.1:11434", "file:///C:/x", "wss://example.com", "ftp://x"):
        assert not is_allowed_request(QUrl(url)), url


def test_navigation_stays_on_the_same_host():
    page = QUrl("bfsim://moon/index.html")
    assert is_allowed_navigation(QUrl("bfsim://moon/other.html"), page)
    assert not is_allowed_navigation(QUrl("bfsim://transistor/index.html"), page)
    assert not is_allowed_navigation(QUrl("https://moon/index.html"), page)


class _FakeRequest:
    """Duck-typed QWebEngineUrlRequestInfo (the real one can't be constructed from Python)."""

    def __init__(self, url: str) -> None:
        self.url = QUrl(url)
        self.blocked = False

    def requestUrl(self):  # noqa: N802
        return self.url

    def resourceType(self):  # noqa: N802
        from PySide6.QtWebEngineCore import QWebEngineUrlRequestInfo

        return QWebEngineUrlRequestInfo.ResourceType.ResourceTypeXhr

    def block(self, value: bool) -> None:
        self.blocked = value


def test_interceptor_blocks_everything_but_the_sandbox():
    interceptor = RequestInterceptor()
    for url, blocked in (("https://example.com/x", True), ("file:///C:/x", True), ("bfsim://moon/a.js", False)):
        request = _FakeRequest(url)
        interceptor.interceptRequest(request)
        assert request.blocked is blocked, url


def test_chromium_flags_keep_user_flags_and_add_ours_once():
    flags = chromium_flags("--enable-logging")
    assert flags.startswith("--enable-logging ")
    assert "--proxy-server=127.0.0.1:9" in flags
    assert chromium_flags(flags) == flags


def test_mount_validates_host(site):
    sandbox = WebSandbox()
    assert sandbox.mount("moon-1", site) == QUrl("bfsim://moon-1/index.html")
    for bad in ("", "has space", "dots.are.out", "-dash", "slash/x"):
        with pytest.raises(ValueError):
            sandbox.mount(bad, site)


def test_prepare_is_done_before_the_app():
    assert web_sandbox._prepared  # conftest calls prepare() before QGuiApplication


def test_probe_page_cannot_get_out():
    """The real thing: Chromium loads the probe page in SandboxedWebView and tries every way out."""
    results = web_selftest.run(timeout_s=30)
    assert web_selftest.failures(results) == []
