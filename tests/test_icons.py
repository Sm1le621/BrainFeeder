from PySide6.QtCore import QSize

from brainfeeder.bridge.icon_provider import IconProvider, recolour


def test_recolour_replaces_only_base_colours():
    svg = '<svg><path stroke="#2E2E38"/><path stroke="#6e6e7c"/><path fill="#EA4335"/></svg>'
    out = recolour(svg, "#DCDCE6")
    assert out.count("#DCDCE6") == 2 and "#EA4335" in out


def test_provider_renders_requested_size():
    pixmap = IconProvider().requestPixmap("chat/DCDCE6", QSize(), QSize(32, 32))
    assert (pixmap.width(), pixmap.height()) == (32, 32)
    img = pixmap.toImage()
    painted = [img.pixelColor(x, y) for x in range(32) for y in range(32) if img.pixelColor(x, y).alpha() > 0]
    assert painted and all(abs(c.red() - 0xDC) < 40 for c in painted)  # recoloured strokes
    missing = IconProvider().requestPixmap("no-such-icon/000000", QSize(), QSize(16, 16))
    assert missing.width() == 16
