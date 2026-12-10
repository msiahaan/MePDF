"""Capture crisp 1920x1080 Microsoft Store listing screenshots from the live MePDF UI."""

from __future__ import annotations

import os
from pathlib import Path
import sys
import tempfile

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QImage, QLinearGradient, QPainter, QPixmap
from PySide6.QtWidgets import QApplication

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from mepdf.core.compressor import CompressionOptions, CompressionPreset, PDFCompressor  # noqa: E402
from mepdf.core.signature_store import SignatureStore  # noqa: E402
from mepdf.core.watermark import WatermarkConfig, WatermarkPosition  # noqa: E402
from mepdf.ui.dialogs.compress_dialog import CompressDialog  # noqa: E402
from mepdf.ui.dialogs.organize_pages_dialog import OrganizePagesDialog  # noqa: E402
from mepdf.ui.dialogs.watermark_dialog import WatermarkDialog  # noqa: E402
from mepdf.ui.main_window import MainWindow  # noqa: E402
from mepdf.ui.theme import ThemeManager, ThemeMode  # noqa: E402


TARGET_W = 1920
TARGET_H = 1080


def _compose_on_1080p(
    window_pixmap: QPixmap,
    overlay_pixmap: QPixmap | None = None,
    dark_bg: bool = True,
    out_path: Path | None = None,
) -> None:
    """Compose crisp widget grabs onto a clean 1920x1080 Store showcase frame."""
    canvas = QImage(TARGET_W, TARGET_H, QImage.Format.Format_ARGB32)
    painter = QPainter(canvas)
    painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, True)

    grad = QLinearGradient(0, 0, TARGET_W, TARGET_H)
    if dark_bg:
        grad.setColorAt(0.0, QColor("#0b1120"))
        grad.setColorAt(1.0, QColor("#172554"))
    else:
        grad.setColorAt(0.0, QColor("#e2e8f0"))
        grad.setColorAt(1.0, QColor("#cbd5e1"))
    painter.fillRect(0, 0, TARGET_W, TARGET_H, grad)

    norm_win = window_pixmap.copy()
    norm_win.setDevicePixelRatio(1.0)
    scaled_win = norm_win.scaled(
        1800,
        1000,
        Qt.AspectRatioMode.KeepAspectRatio,
        Qt.TransformationMode.SmoothTransformation,
    )
    wx = (TARGET_W - scaled_win.width()) // 2
    wy = (TARGET_H - scaled_win.height()) // 2

    # Soft shadow card around main window
    painter.setPen(Qt.PenStyle.NoPen)
    painter.setBrush(QColor(0, 0, 0, 95))
    painter.drawRoundedRect(wx + 8, wy + 10, scaled_win.width(), scaled_win.height(), 10, 10)
    painter.drawPixmap(wx, wy, scaled_win)

    if overlay_pixmap is not None and not overlay_pixmap.isNull():
        norm_ov = overlay_pixmap.copy()
        norm_ov.setDevicePixelRatio(1.0)
        scaled_ov = norm_ov.scaled(
            1160,
            840,
            Qt.AspectRatioMode.KeepAspectRatio,
            Qt.TransformationMode.SmoothTransformation,
        )
        ox = (TARGET_W - scaled_ov.width()) // 2
        oy = (TARGET_H - scaled_ov.height()) // 2
        painter.fillRect(0, 0, TARGET_W, TARGET_H, QColor(2, 6, 23, 120))
        painter.setBrush(QColor(0, 0, 0, 130))
        painter.drawRoundedRect(ox + 10, oy + 12, scaled_ov.width(), scaled_ov.height(), 10, 10)
        painter.drawPixmap(ox, oy, scaled_ov)

    painter.end()
    if out_path is not None:
        out_path.parent.mkdir(parents=True, exist_ok=True)
        canvas.save(str(out_path), "PNG")


def _grab_hi_res(widget) -> QPixmap:
    widget.repaint()
    QApplication.processEvents()
    return widget.grab()


def main() -> int:
    app = QApplication.instance() or QApplication(sys.argv)
    out_dir = ROOT_DIR / "packaging" / "windows" / "store_assets"
    out_dir.mkdir(parents=True, exist_ok=True)

    with tempfile.TemporaryDirectory() as tmp:
        tmp_path = Path(tmp)
        store = SignatureStore(storage_dir=tmp_path / "sigs")
        sig_img = SignatureStore.render_typed_signature("Alex Rivera")
        store.save_signature("Alex Rivera", sig_img)

        theme_mgr = ThemeManager(initial_mode=ThemeMode.DARK)
        theme_mgr.apply_to_app()

        win = MainWindow(theme_manager=theme_mgr, signature_store=store)
        win.setAttribute(Qt.WidgetAttribute.WA_DontShowOnScreen, True)
        win.resize(1380, 780)
        win.show()

        tab = win.action_open_sample_pdf()
        win.action_new_blank_pdf()
        win.tab_widget.setCurrentWidget(tab)

        ctrl = tab.controller
        ctrl.add_highlight(0, (72, 148, 420, 170), (1.0, 0.92, 0.23))
        ctrl.add_sticky_note(0, (445, 160), "Approved for Q4 publication.")
        ctrl.apply_watermark(
            WatermarkConfig(
                text="CONFIDENTIAL",
                opacity=0.22,
                rotation=-38.0,
                position=WatermarkPosition.CENTER,
            )
        )
        ctrl.set_zoom(1.15)
        app.processEvents()

        # 1. Dark theme workspace with highlighted, noted, and watermarked PDF
        _compose_on_1080p(
            _grab_hi_res(win),
            dark_bg=True,
            out_path=out_dir / "01_workspace_dark.png",
        )

        # 2. Watermark Dialog live preview
        wm_dlg = WatermarkDialog(ctrl, win)
        wm_dlg.setAttribute(Qt.WidgetAttribute.WA_DontShowOnScreen, True)
        wm_dlg.resize(880, 620)
        wm_dlg.text_edit.setPlainText("CONFIDENTIAL")
        wm_dlg.refresh_preview()
        wm_dlg.show()
        app.processEvents()
        _compose_on_1080p(
            _grab_hi_res(win),
            overlay_pixmap=_grab_hi_res(wm_dlg),
            dark_bg=True,
            out_path=out_dir / "02_watermark_preview.png",
        )
        wm_dlg.close()

        # 3. Light theme workspace
        win.action_toggle_theme()
        app.processEvents()
        _compose_on_1080p(
            _grab_hi_res(win),
            dark_bg=False,
            out_path=out_dir / "03_workspace_light.png",
        )

        # 4. Page Organizer Grid dialog
        org_dlg = OrganizePagesDialog(ctrl, win)
        org_dlg.setAttribute(Qt.WidgetAttribute.WA_DontShowOnScreen, True)
        org_dlg.resize(820, 560)
        org_dlg.show()
        app.processEvents()
        _compose_on_1080p(
            _grab_hi_res(win),
            overlay_pixmap=_grab_hi_res(org_dlg),
            dark_bg=False,
            out_path=out_dir / "04_organize_pages.png",
        )
        org_dlg.close()

        # 5. Compress PDF dialog in Dark theme
        win.action_toggle_theme()
        comp_dlg = CompressDialog(ctrl, win)
        comp_dlg.setAttribute(Qt.WidgetAttribute.WA_DontShowOnScreen, True)
        comp_dlg.show()
        comp_dlg.start_preview_compression()
        app.processEvents()
        if comp_dlg._worker is not None:
            comp_dlg._worker.wait(8000)
            app.processEvents()
        _compose_on_1080p(
            _grab_hi_res(win),
            overlay_pixmap=_grab_hi_res(comp_dlg),
            dark_bg=True,
            out_path=out_dir / "05_compress_pdf.png",
        )
        comp_dlg.close()
        win.close()

    print(f"Captured Store screenshots in {out_dir}:")
    for p in sorted(out_dir.glob("*.png")):
        print(f" - {p.name} ({p.stat().st_size} bytes)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
