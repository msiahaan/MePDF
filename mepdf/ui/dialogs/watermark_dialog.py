"""PDF Watermark Configuration & Live WYSIWYG Preview Dialog."""

from __future__ import annotations

from pathlib import Path
from typing import Optional

from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QColor, QImage, QPixmap, QResizeEvent, QShowEvent
from PySide6.QtWidgets import (
    QApplication,
    QCheckBox,
    QColorDialog,
    QComboBox,
    QDialog,
    QFileDialog,
    QFormLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QSlider,
    QSpinBox,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from mepdf.core.document_controller import PDFDocumentController
from mepdf.core.watermark import (
    WATERMARK_FONT_OPTIONS,
    WatermarkConfig,
    WatermarkEngine,
    WatermarkLayer,
    WatermarkPageScope,
    WatermarkPosition,
    WatermarkType,
)


class WatermarkDialog(QDialog):
    """Modal dialog for configuring Text or Image/Logo PDF watermarks with live preview."""

    TEXT_PRESETS = ["CONFIDENTIAL", "DRAFT", "DO NOT COPY", "SAMPLE"]

    COLOR_PRESETS: list[tuple[str, tuple[float, float, float], str]] = [
        ("Slate Gray", (0.55, 0.55, 0.55), "#8c8c8c"),
        ("Crimson Red", (0.82, 0.16, 0.16), "#d12929"),
        ("Royal Blue", (0.15, 0.38, 0.85), "#2661d9"),
        ("Charcoal", (0.18, 0.20, 0.24), "#2e333d"),
        ("Emerald", (0.08, 0.55, 0.36), "#148c5c"),
    ]

    POSITION_OPTIONS: list[tuple[str, WatermarkPosition]] = [
        ("Center", WatermarkPosition.CENTER),
        ("Tile Across Page", WatermarkPosition.TILE),
        ("Top Left", WatermarkPosition.TOP_LEFT),
        ("Top Center", WatermarkPosition.TOP_CENTER),
        ("Top Right", WatermarkPosition.TOP_RIGHT),
        ("Bottom Left", WatermarkPosition.BOTTOM_LEFT),
        ("Bottom Center", WatermarkPosition.BOTTOM_CENTER),
        ("Bottom Right", WatermarkPosition.BOTTOM_RIGHT),
    ]

    def __init__(
        self,
        controller: PDFDocumentController,
        parent: Optional[QWidget] = None,
    ) -> None:
        super().__init__(parent)
        self.controller = controller
        self.setWindowTitle(f"Add Watermark — {controller.raw_title}")

        screen = QApplication.primaryScreen()
        avail = screen.availableGeometry() if screen is not None else None
        init_w = min(880, int(avail.width() * 0.90)) if avail is not None else 860
        init_h = min(640, int(avail.height() * 0.85)) if avail is not None else 620
        self.setMinimumSize(700, 480)
        self.resize(init_w, init_h)

        self._text_color: tuple[float, float, float] = (0.55, 0.55, 0.55)
        self._image_bytes: bytes = b""
        self._image_name: str = ""
        self._preview_page_index: int = max(0, controller.current_page)
        self._result_config: Optional[WatermarkConfig] = None
        self._syncing_rotation = False
        self._last_preview_qimg: Optional[QImage] = None

        self._preview_timer = QTimer(self)
        self._preview_timer.setSingleShot(True)
        self._preview_timer.setInterval(60)
        self._preview_timer.timeout.connect(self.refresh_preview)

        self._build_ui()
        self.refresh_preview()

    # ------------------------------------------------------------------
    # UI Construction
    # ------------------------------------------------------------------
    def _build_ui(self) -> None:
        outer = QVBoxLayout(self)
        outer.setContentsMargins(10, 10, 10, 10)
        outer.setSpacing(8)

        body = QHBoxLayout()
        body.setSpacing(12)
        outer.addLayout(body, stretch=1)

        # Left Column: Scrollable Controls (so footer stays pinned on compact screens)
        left_scroll = QScrollArea()
        left_scroll.setWidgetResizable(True)
        left_scroll.setFrameShape(QScrollArea.Shape.NoFrame)
        left_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        body.addWidget(left_scroll, stretch=5)

        left_container = QWidget()
        left_col = QVBoxLayout(left_container)
        left_col.setContentsMargins(0, 0, 6, 0)
        left_col.setSpacing(6)
        left_scroll.setWidget(left_container)

        # 1. Type Tabs (Text | Image)
        self.type_tabs = QTabWidget()
        self.type_tabs.currentChanged.connect(self._schedule_preview)
        left_col.addWidget(self.type_tabs)

        # --- Tab 0: Text Watermark ---
        text_tab = QWidget()
        text_layout = QVBoxLayout(text_tab)
        text_layout.setSpacing(6)

        self.text_edit = QPlainTextEdit("CONFIDENTIAL")
        self.text_edit.setPlaceholderText("Enter watermark text (supports multiple lines)...")
        self.text_edit.setMaximumHeight(54)
        self.text_edit.textChanged.connect(self._schedule_preview)
        text_layout.addWidget(self.text_edit)

        preset_row = QHBoxLayout()
        preset_row.addWidget(QLabel("Presets:"))
        for label in self.TEXT_PRESETS:
            btn = QPushButton(label)
            btn.setProperty("compact", True)
            btn.clicked.connect(
                lambda _checked=False, txt=label: self._set_preset_text(txt)
            )
            preset_row.addWidget(btn)
        preset_row.addStretch()
        text_layout.addLayout(preset_row)

        text_form = QFormLayout()
        self.font_combo = QComboBox()
        for label, code in WATERMARK_FONT_OPTIONS:
            self.font_combo.addItem(label, code)
        self.font_combo.currentIndexChanged.connect(self._schedule_preview)
        text_form.addRow("Font:", self.font_combo)

        self.spin_font_size = QSpinBox()
        self.spin_font_size.setRange(8, 200)
        self.spin_font_size.setValue(54)
        self.spin_font_size.setSuffix(" pt")
        self.spin_font_size.valueChanged.connect(self._schedule_preview)
        text_form.addRow("Font Size:", self.spin_font_size)

        color_row = QHBoxLayout()
        self._color_swatch_btns: list[tuple[QPushButton, tuple[float, float, float], str]] = []
        for name, rgb, hex_code in self.COLOR_PRESETS:
            sw = QPushButton()
            sw.setToolTip(name)
            sw.setFixedSize(24, 24)
            sw.clicked.connect(lambda _c=False, val=rgb: self._set_text_color(val))
            color_row.addWidget(sw)
            self._color_swatch_btns.append((sw, rgb, hex_code))

        self.btn_custom_color = QPushButton("Custom...")
        self.btn_custom_color.clicked.connect(self._pick_custom_color)
        color_row.addWidget(self.btn_custom_color)
        color_row.addStretch()
        text_form.addRow("Color:", color_row)
        text_layout.addLayout(text_form)
        self._update_color_swatches()

        self.type_tabs.addTab(text_tab, "🔤 Text")

        # --- Tab 1: Image / Logo Watermark ---
        img_tab = QWidget()
        img_layout = QVBoxLayout(img_tab)
        img_layout.setSpacing(8)

        browse_row = QHBoxLayout()
        self.btn_browse_image = QPushButton("Browse Image / Logo...")
        self.btn_browse_image.setProperty("primary", True)
        self.btn_browse_image.clicked.connect(self._on_browse_image)
        browse_row.addWidget(self.btn_browse_image)

        self.lbl_image_info = QLabel("No image selected.")
        self.lbl_image_info.setWordWrap(True)
        browse_row.addWidget(self.lbl_image_info, stretch=1)
        img_layout.addLayout(browse_row)

        self.chk_remove_bg = QCheckBox("Remove white background (make transparent)")
        self.chk_remove_bg.setChecked(False)
        self.chk_remove_bg.toggled.connect(self._schedule_preview)
        img_layout.addWidget(self.chk_remove_bg)

        img_form = QFormLayout()
        scale_row = QHBoxLayout()
        self.slider_img_scale = QSlider(Qt.Orientation.Horizontal)
        self.slider_img_scale.setRange(10, 100)
        self.slider_img_scale.setValue(35)
        self.slider_img_scale.valueChanged.connect(self._on_img_scale_changed)
        scale_row.addWidget(self.slider_img_scale)

        self.lbl_img_scale = QLabel("35%")
        self.lbl_img_scale.setMinimumWidth(38)
        scale_row.addWidget(self.lbl_img_scale)
        img_form.addRow("Size (% of page):", scale_row)
        img_layout.addLayout(img_form)
        img_layout.addStretch()

        self.type_tabs.addTab(img_tab, "🖼 Image / Logo")

        # 2. Appearance & Placement
        place_group = QGroupBox("Appearance && Placement")
        place_form = QFormLayout(place_group)
        place_form.setVerticalSpacing(5)

        op_row = QHBoxLayout()
        self.slider_opacity = QSlider(Qt.Orientation.Horizontal)
        self.slider_opacity.setRange(5, 100)
        self.slider_opacity.setValue(28)
        self.slider_opacity.valueChanged.connect(self._on_opacity_changed)
        op_row.addWidget(self.slider_opacity)

        self.lbl_opacity = QLabel("28%")
        self.lbl_opacity.setMinimumWidth(38)
        op_row.addWidget(self.lbl_opacity)
        place_form.addRow("Opacity:", op_row)

        rot_row = QHBoxLayout()
        self.slider_rotation = QSlider(Qt.Orientation.Horizontal)
        self.slider_rotation.setRange(-180, 180)
        self.slider_rotation.setValue(-45)
        self.slider_rotation.valueChanged.connect(self._on_rotation_slider_changed)
        rot_row.addWidget(self.slider_rotation, stretch=1)

        self.spin_rotation = QSpinBox()
        self.spin_rotation.setRange(-180, 180)
        self.spin_rotation.setValue(-45)
        self.spin_rotation.setSuffix("°")
        self.spin_rotation.valueChanged.connect(self._on_rotation_spin_changed)
        rot_row.addWidget(self.spin_rotation)
        place_form.addRow("Rotation:", rot_row)

        rot_presets = QHBoxLayout()
        for deg in (-45, 0, 45, 90):
            b = QPushButton(f"{deg}°")
            b.clicked.connect(lambda _c=False, d=deg: self.spin_rotation.setValue(d))
            rot_presets.addWidget(b)
        rot_presets.addStretch()
        place_form.addRow("", rot_presets)

        self.position_combo = QComboBox()
        for label, pos in self.POSITION_OPTIONS:
            self.position_combo.addItem(label, pos)
        self.position_combo.currentIndexChanged.connect(self._on_position_changed)
        place_form.addRow("Position:", self.position_combo)

        self.spin_tile_spacing = QSpinBox()
        self.spin_tile_spacing.setRange(40, 400)
        self.spin_tile_spacing.setSingleStep(10)
        self.spin_tile_spacing.setValue(140)
        self.spin_tile_spacing.setSuffix(" pt")
        self.spin_tile_spacing.setEnabled(False)
        self.spin_tile_spacing.valueChanged.connect(self._schedule_preview)
        place_form.addRow("Tile Spacing:", self.spin_tile_spacing)

        self.layer_combo = QComboBox()
        self.layer_combo.addItem("In Front of Content (Overlay)", WatermarkLayer.IN_FRONT)
        self.layer_combo.addItem("Behind Page Content (Underlay)", WatermarkLayer.BEHIND)
        self.layer_combo.currentIndexChanged.connect(self._schedule_preview)
        place_form.addRow("Layer Order:", self.layer_combo)

        left_col.addWidget(place_group)

        # 3. Target Page Range
        pages_group = QGroupBox("Page Range")
        pages_form = QFormLayout(pages_group)
        pages_form.setVerticalSpacing(5)

        cur_1 = self.controller.current_page + 1
        self.scope_combo = QComboBox()
        self.scope_combo.addItem(
            f"All Pages (1–{self.controller.page_count})", WatermarkPageScope.ALL
        )
        self.scope_combo.addItem(
            f"Current Page (Page {cur_1})", WatermarkPageScope.CURRENT
        )
        self.scope_combo.addItem("Odd Pages Only", WatermarkPageScope.ODD)
        self.scope_combo.addItem("Even Pages Only", WatermarkPageScope.EVEN)
        self.scope_combo.addItem("Custom Page Range...", WatermarkPageScope.CUSTOM)
        self.scope_combo.currentIndexChanged.connect(self._on_scope_changed)
        pages_form.addRow("Apply To:", self.scope_combo)

        self.range_input = QLineEdit()
        self.range_input.setPlaceholderText("e.g. 1-3, 5")
        self.range_input.setEnabled(False)
        self.range_input.textChanged.connect(self._schedule_preview)
        pages_form.addRow("Pages:", self.range_input)

        self.lbl_scope_summary = QLabel()
        self.lbl_scope_summary.setWordWrap(True)
        pages_form.addRow("", self.lbl_scope_summary)

        left_col.addWidget(pages_group)
        left_col.addStretch(1)

        # Right Column: Live WYSIWYG Preview
        preview_group = QGroupBox("Live Preview")
        preview_layout = QVBoxLayout(preview_group)
        body.addWidget(preview_group, stretch=4)

        nav_row = QHBoxLayout()
        self.btn_prev_preview = QPushButton("◀")
        self.btn_prev_preview.setFixedWidth(30)
        self.btn_prev_preview.clicked.connect(lambda: self._step_preview_page(-1))
        nav_row.addWidget(self.btn_prev_preview)

        self.lbl_preview_page = QLabel("Page 1 of 1")
        nav_row.addWidget(self.lbl_preview_page)

        self.btn_next_preview = QPushButton("▶")
        self.btn_next_preview.setFixedWidth(30)
        self.btn_next_preview.clicked.connect(lambda: self._step_preview_page(1))
        nav_row.addWidget(self.btn_next_preview)

        nav_row.addStretch()
        self.lbl_preview_badge = QLabel("Watermarked")
        nav_row.addWidget(self.lbl_preview_badge)
        preview_layout.addLayout(nav_row)

        self.preview_label = QLabel()
        self.preview_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.preview_label.setMinimumSize(240, 260)
        self.preview_label.setSizePolicy(
            QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Ignored
        )
        self.preview_label.setStyleSheet(
            "background-color: #121216; border: 1px solid #334155; border-radius: 6px; padding: 6px;"
        )
        preview_layout.addWidget(self.preview_label, stretch=1)

        self.btn_preview_apply = QPushButton("✔ Apply Watermark")
        self.btn_preview_apply.setProperty("primary", True)
        self.btn_preview_apply.setToolTip(
            "Apply this watermark configuration to the selected PDF pages"
        )
        self.btn_preview_apply.clicked.connect(self._on_apply_clicked)
        preview_layout.addWidget(self.btn_preview_apply)

        # Footer Buttons (always pinned outside scroll area)
        footer = QHBoxLayout()
        footer.addStretch()

        self.btn_cancel = QPushButton("Cancel")
        self.btn_cancel.clicked.connect(self.reject)
        footer.addWidget(self.btn_cancel)

        self.btn_apply = QPushButton("Apply Watermark")
        self.btn_apply.setProperty("primary", True)
        self.btn_apply.setDefault(True)
        self.btn_apply.clicked.connect(self._on_apply_clicked)
        footer.addWidget(self.btn_apply)

        outer.addLayout(footer)

    # ------------------------------------------------------------------
    # Control Handlers & State Extraction
    # ------------------------------------------------------------------
    def _set_preset_text(self, text: str) -> None:
        self.text_edit.setPlainText(text)

    def _set_text_color(self, rgb: tuple[float, float, float]) -> None:
        self._text_color = rgb
        self._update_color_swatches()
        self._schedule_preview()

    def _pick_custom_color(self) -> None:
        initial = QColor.fromRgbF(
            self._text_color[0], self._text_color[1], self._text_color[2]
        )
        chosen = QColorDialog.getColor(initial, self, "Select Watermark Text Color")
        if chosen.isValid():
            self._set_text_color((chosen.redF(), chosen.greenF(), chosen.blueF()))

    def _update_color_swatches(self) -> None:
        for btn, rgb, hex_code in self._color_swatch_btns:
            selected = all(abs(a - b) < 1e-2 for a, b in zip(rgb, self._text_color))
            border = "3px solid #2563eb" if selected else "1px solid #64748b"
            btn.setStyleSheet(
                f"background-color: {hex_code}; border: {border}; border-radius: 12px;"
            )

    def _on_browse_image(self) -> None:
        file_path, _ = QFileDialog.getOpenFileName(
            self,
            "Select Watermark Image / Logo",
            "",
            "Images (*.png *.jpg *.jpeg *.bmp *.webp)",
        )
        if not file_path:
            return
        try:
            data = Path(file_path).read_bytes()
        except OSError as exc:
            QMessageBox.warning(self, "Read Error", f"Could not read image:\n{exc}")
            return
        probe = QImage.fromData(data)
        if probe.isNull():
            QMessageBox.warning(
                self,
                "Invalid Image",
                "Could not decode the selected file as an image.",
            )
            return
        self.set_image_bytes(data, Path(file_path).name, probe.width(), probe.height())

    def set_image_bytes(
        self,
        image_bytes: bytes,
        name: str = "image.png",
        width: int = 0,
        height: int = 0,
    ) -> None:
        """Programmatically or interactively set the image watermark payload."""
        self._image_bytes = image_bytes
        self._image_name = name
        if width > 0 and height > 0:
            self.lbl_image_info.setText(f"<b>{name}</b> ({width}×{height} px)")
        else:
            self.lbl_image_info.setText(f"<b>{name}</b>")
        self._schedule_preview()

    def _on_img_scale_changed(self, value: int) -> None:
        self.lbl_img_scale.setText(f"{value}%")
        self._schedule_preview()

    def _on_opacity_changed(self, value: int) -> None:
        self.lbl_opacity.setText(f"{value}%")
        self._schedule_preview()

    def _on_rotation_slider_changed(self, value: int) -> None:
        if self._syncing_rotation:
            return
        self._syncing_rotation = True
        self.spin_rotation.setValue(value)
        self._syncing_rotation = False
        self._schedule_preview()

    def _on_rotation_spin_changed(self, value: int) -> None:
        if self._syncing_rotation:
            return
        self._syncing_rotation = True
        self.slider_rotation.setValue(value)
        self._syncing_rotation = False
        self._schedule_preview()

    def _on_position_changed(self) -> None:
        pos = self.position_combo.currentData()
        self.spin_tile_spacing.setEnabled(pos == WatermarkPosition.TILE)
        self._schedule_preview()

    def _on_scope_changed(self) -> None:
        scope = self.scope_combo.currentData()
        self.range_input.setEnabled(scope == WatermarkPageScope.CUSTOM)
        self._schedule_preview()

    def _step_preview_page(self, delta: int) -> None:
        total = self.controller.page_count
        if total <= 0:
            return
        self._preview_page_index = max(
            0, min(self._preview_page_index + delta, total - 1)
        )
        self.refresh_preview()

    def _schedule_preview(self) -> None:
        self._preview_timer.start()

    def current_config(self) -> WatermarkConfig:
        """Build a `WatermarkConfig` from the current dialog widget values."""
        wm_type = (
            WatermarkType.IMAGE
            if self.type_tabs.currentIndex() == 1
            else WatermarkType.TEXT
        )
        font_code = str(self.font_combo.currentData() or "hebo")
        pos_raw = self.position_combo.currentData()
        layer_raw = self.layer_combo.currentData()
        scope_raw = self.scope_combo.currentData()

        pos = (
            pos_raw
            if isinstance(pos_raw, WatermarkPosition)
            else WatermarkPosition(str(pos_raw))
            if pos_raw is not None
            else WatermarkPosition.CENTER
        )
        layer = (
            layer_raw
            if isinstance(layer_raw, WatermarkLayer)
            else WatermarkLayer(str(layer_raw))
            if layer_raw is not None
            else WatermarkLayer.IN_FRONT
        )
        scope = (
            scope_raw
            if isinstance(scope_raw, WatermarkPageScope)
            else WatermarkPageScope(str(scope_raw))
            if scope_raw is not None
            else WatermarkPageScope.ALL
        )

        return WatermarkConfig(
            watermark_type=wm_type,
            text=self.text_edit.toPlainText(),
            font_name=font_code,
            font_size=float(self.spin_font_size.value()),
            color=self._text_color,
            image_bytes=self._image_bytes,
            image_scale=self.slider_img_scale.value() / 100.0,
            remove_white_background=self.chk_remove_bg.isChecked(),
            opacity=self.slider_opacity.value() / 100.0,
            rotation=float(self.spin_rotation.value()),
            position=pos,
            layer=layer,
            tile_spacing=float(self.spin_tile_spacing.value()),
            page_scope=scope,
            page_range_text=self.range_input.text(),
            current_page=self.controller.current_page,
        )

    def refresh_preview(self) -> None:
        """Re-render the live WYSIWYG single-page preview."""
        total = self.controller.page_count
        if total <= 0:
            return
        self._preview_page_index = max(0, min(self._preview_page_index, total - 1))
        self.lbl_preview_page.setText(f"Page {self._preview_page_index + 1} of {total}")
        self.btn_prev_preview.setEnabled(self._preview_page_index > 0)
        self.btn_next_preview.setEnabled(self._preview_page_index < total - 1)

        cfg = self.current_config()

        # Update page scope summary
        try:
            targets = WatermarkEngine.resolve_target_pages(total, cfg)
            self.lbl_scope_summary.setText(
                f"Will apply watermark to <b>{len(targets)}</b> of {total} page(s)."
            )
            self.lbl_scope_summary.setStyleSheet("")
        except ValueError as exc:
            self.lbl_scope_summary.setText(str(exc))
            self.lbl_scope_summary.setStyleSheet("color: #ef4444;")

        dpr = max(1.0, float(self.devicePixelRatioF()))
        qimg, is_targeted = WatermarkEngine.render_preview_page(
            self.controller.pdf_bytes,
            self._preview_page_index,
            cfg,
            zoom=0.58,
            dpr=dpr,
        )

        if cfg.watermark_type == WatermarkType.IMAGE and not cfg.image_bytes:
            self.lbl_preview_badge.setText("Select an image")
        elif is_targeted:
            self.lbl_preview_badge.setText("✔ Preview Watermarked")
        else:
            self.lbl_preview_badge.setText("Skipped by page range")

        self._last_preview_qimg = qimg if not qimg.isNull() else None
        self._update_preview_pixmap()

    def _update_preview_pixmap(self) -> None:
        if self._last_preview_qimg is None or self._last_preview_qimg.isNull():
            return
        dpr = max(1.0, float(self.devicePixelRatioF()))
        avail_w = max(180, self.preview_label.width() - 12)
        avail_h = max(180, self.preview_label.height() - 12)
        pix = QPixmap.fromImage(self._last_preview_qimg)
        scaled = pix.scaled(
            int(avail_w * dpr),
            int(avail_h * dpr),
            Qt.AspectRatioMode.KeepAspectRatio,
            Qt.TransformationMode.SmoothTransformation,
        )
        scaled.setDevicePixelRatio(dpr)
        self.preview_label.setPixmap(scaled)

    def showEvent(self, event: QShowEvent) -> None:
        super().showEvent(event)
        self._update_preview_pixmap()

    def resizeEvent(self, event: QResizeEvent) -> None:
        super().resizeEvent(event)
        self._update_preview_pixmap()

    def _on_apply_clicked(self) -> None:
        cfg = self.current_config()
        if cfg.watermark_type == WatermarkType.TEXT and not cfg.text.strip():
            QMessageBox.information(
                self,
                "Watermark Text Required",
                "Please enter watermark text before applying.",
            )
            return
        if cfg.watermark_type == WatermarkType.IMAGE and not cfg.image_bytes:
            QMessageBox.information(
                self,
                "Watermark Image Required",
                "Please browse and select an image file before applying.",
            )
            return
        try:
            targets = WatermarkEngine.resolve_target_pages(
                self.controller.page_count, cfg
            )
        except ValueError as exc:
            QMessageBox.warning(self, "Invalid Page Range", str(exc))
            return
        if not targets:
            QMessageBox.information(
                self,
                "No Pages Selected",
                "No pages match the selected page range.",
            )
            return

        self._result_config = cfg
        self.accept()

    def result_config(self) -> Optional[WatermarkConfig]:
        return self._result_config
