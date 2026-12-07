"""PDF Compression & Save Dialog powered by PDFCompressor and PyMuPDF."""

from __future__ import annotations

from typing import Optional
from PySide6.QtCore import Qt, QThread, Signal
from PySide6.QtWidgets import (
    QButtonGroup,
    QCheckBox,
    QDialog,
    QFileDialog,
    QFormLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QMessageBox,
    QProgressBar,
    QPushButton,
    QRadioButton,
    QSlider,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from mepdf.core.compressor import (
    CompressionOptions,
    CompressionPreset,
    CompressionResult,
    PDFCompressor,
    format_byte_size,
)
from mepdf.core.document_controller import PDFDocumentController


class _CompressionWorker(QThread):
    """Background worker thread running PDFCompressor.compress without blocking the UI."""

    finishedResult = Signal(object)  # CompressionResult
    failed = Signal(str)

    def __init__(
        self,
        pdf_bytes: bytes,
        options: CompressionOptions,
        parent: Optional[QWidget] = None,
    ) -> None:
        super().__init__(parent)
        self._pdf_bytes = pdf_bytes
        self._options = options

    def run(self) -> None:
        try:
            result = PDFCompressor.compress(self._pdf_bytes, self._options)
            self.finishedResult.emit(result)
        except Exception as exc:
            self.failed.emit(str(exc))


class CompressDialog(QDialog):
    """Modal dialog for configuring PDF compression, previewing size savings, and saving."""

    def __init__(
        self,
        controller: PDFDocumentController,
        parent: Optional[QWidget] = None,
    ) -> None:
        super().__init__(parent)
        self.controller = controller
        self.setWindowTitle("Compress PDF Document")
        self.resize(520, 560)

        self._syncing_controls = False
        self._worker: Optional[_CompressionWorker] = None
        self._cached_options: Optional[CompressionOptions] = None
        self._cached_result: Optional[CompressionResult] = None
        self._save_after_compression: bool = False

        self.saved_path: Optional[str] = None
        self.saved_result: Optional[CompressionResult] = None
        self.open_in_new_tab: bool = True

        self._build_ui()
        self._apply_preset_to_controls(CompressionPreset.BALANCED)

    # ------------------------------------------------------------------
    # UI Construction
    # ------------------------------------------------------------------
    def _build_ui(self) -> None:
        root = QVBoxLayout(self)
        root.setSpacing(10)

        orig_bytes = len(self.controller.pdf_bytes)
        pages = self.controller.page_count
        header = QLabel(
            f"<b>{self.controller.raw_title}</b><br>"
            f"Current size: <b>{format_byte_size(orig_bytes)}</b> &nbsp;|&nbsp; "
            f"{pages} {'page' if pages == 1 else 'pages'}"
        )
        header.setWordWrap(True)
        root.addWidget(header)

        pending_redacts = self.controller.pending_redactions_count()
        if pending_redacts > 0:
            warn = QLabel(
                f"⚠️ Note: This document has {pending_redacts} unapplied redaction mark(s). "
                "Apply redactions first if you want sensitive content permanently scrubbed."
            )
            warn.setWordWrap(True)
            warn.setStyleSheet(
                "background-color: rgba(245, 158, 11, 0.16); "
                "border: 1px solid #d97706; border-radius: 6px; padding: 6px 8px;"
            )
            root.addWidget(warn)

        # Preset selection group
        preset_group = QGroupBox("Compression Level")
        preset_layout = QVBoxLayout(preset_group)
        self.preset_btn_group = QButtonGroup(self)

        self.rb_lossless = QRadioButton(
            "Lossless — Maximum Quality (object & stream optimization, no image downsampling)"
        )
        self.rb_balanced = QRadioButton(
            "Balanced — Recommended (150 DPI images, 75% quality, font subsetting)"
        )
        self.rb_maximum = QRadioButton(
            "Maximum Compression — Smallest File (96 DPI images, 55% quality)"
        )
        self.rb_custom = QRadioButton("Custom Settings")

        self.rb_balanced.setChecked(True)

        for rb, preset in (
            (self.rb_lossless, CompressionPreset.LOSSLESS),
            (self.rb_balanced, CompressionPreset.BALANCED),
            (self.rb_maximum, CompressionPreset.MAXIMUM),
            (self.rb_custom, CompressionPreset.CUSTOM),
        ):
            self.preset_btn_group.addButton(rb)
            preset_layout.addWidget(rb)
            rb.toggled.connect(
                lambda checked, p=preset: self._on_preset_toggled(p, checked)
            )

        root.addWidget(preset_group)

        # Custom tuning options
        self.options_group = QGroupBox("Compression Options")
        opt_form = QFormLayout(self.options_group)

        self.chk_downsample = QCheckBox("Downsample & recompress embedded images")
        self.chk_downsample.toggled.connect(self._on_custom_control_changed)
        opt_form.addRow(self.chk_downsample)

        dpi_row = QHBoxLayout()
        self.spin_dpi_target = QSpinBox()
        self.spin_dpi_target.setRange(72, 300)
        self.spin_dpi_target.setSingleStep(10)
        self.spin_dpi_target.setSuffix(" DPI")
        self.spin_dpi_target.valueChanged.connect(self._on_custom_control_changed)
        dpi_row.addWidget(self.spin_dpi_target)

        dpi_row.addWidget(QLabel("for images above"))
        self.spin_dpi_threshold = QSpinBox()
        self.spin_dpi_threshold.setRange(72, 600)
        self.spin_dpi_threshold.setSingleStep(10)
        self.spin_dpi_threshold.setSuffix(" DPI")
        self.spin_dpi_threshold.valueChanged.connect(self._on_custom_control_changed)
        dpi_row.addWidget(self.spin_dpi_threshold)
        dpi_row.addStretch()
        opt_form.addRow("Target Image Resolution:", dpi_row)

        quality_row = QHBoxLayout()
        self.slider_quality = QSlider(Qt.Orientation.Horizontal)
        self.slider_quality.setRange(30, 95)
        self.slider_quality.valueChanged.connect(self._on_quality_changed)
        quality_row.addWidget(self.slider_quality)

        self.lbl_quality_val = QLabel("75%")
        self.lbl_quality_val.setMinimumWidth(38)
        quality_row.addWidget(self.lbl_quality_val)
        opt_form.addRow("JPEG Image Quality:", quality_row)

        self.chk_grayscale = QCheckBox("Convert images to grayscale (smaller scanned docs)")
        self.chk_grayscale.toggled.connect(self._on_custom_control_changed)
        opt_form.addRow(self.chk_grayscale)

        self.chk_subset_fonts = QCheckBox("Subset embedded fonts (remove unused glyphs)")
        self.chk_subset_fonts.toggled.connect(self._on_custom_control_changed)
        opt_form.addRow(self.chk_subset_fonts)

        self.chk_strip_metadata = QCheckBox("Strip document metadata & embedded thumbnails")
        self.chk_strip_metadata.toggled.connect(self._on_custom_control_changed)
        opt_form.addRow(self.chk_strip_metadata)

        root.addWidget(self.options_group)

        # Preview & result card
        preview_group = QGroupBox("Estimated Output Size")
        preview_layout = QVBoxLayout(preview_group)

        preview_row = QHBoxLayout()
        self.lbl_preview_status = QLabel(
            "Click 'Preview Compressed Size' to calculate exact savings before saving."
        )
        self.lbl_preview_status.setWordWrap(True)
        preview_row.addWidget(self.lbl_preview_status, 1)

        self.btn_preview = QPushButton("Preview Compressed Size")
        self.btn_preview.clicked.connect(self.start_preview_compression)
        preview_row.addWidget(self.btn_preview)
        preview_layout.addLayout(preview_row)

        self.progress_bar = QProgressBar()
        self.progress_bar.setRange(0, 0)  # Indeterminate busy indicator
        self.progress_bar.setVisible(False)
        self.progress_bar.setMaximumHeight(12)
        preview_layout.addWidget(self.progress_bar)

        root.addWidget(preview_group)

        # Post-save option
        self.chk_open_new_tab = QCheckBox("Open compressed PDF in a new tab after saving")
        self.chk_open_new_tab.setChecked(True)
        root.addWidget(self.chk_open_new_tab)

        # Bottom action buttons
        btn_row = QHBoxLayout()
        btn_row.addStretch()

        self.btn_cancel = QPushButton("Cancel")
        self.btn_cancel.clicked.connect(self.reject)
        btn_row.addWidget(self.btn_cancel)

        self.btn_save = QPushButton("Compress && Save As...")
        self.btn_save.setProperty("primary", True)
        self.btn_save.clicked.connect(self._on_compress_and_save_clicked)
        btn_row.addWidget(self.btn_save)

        root.addLayout(btn_row)

    # ------------------------------------------------------------------
    # Preset & Option State Management
    # ------------------------------------------------------------------
    def _apply_preset_to_controls(self, preset: CompressionPreset) -> None:
        opts = CompressionOptions.from_preset(preset)
        self._syncing_controls = True
        try:
            self.chk_downsample.setChecked(opts.downsample_images)
            self.spin_dpi_target.setValue(opts.dpi_target)
            self.spin_dpi_threshold.setValue(opts.dpi_threshold)
            self.slider_quality.setValue(opts.jpeg_quality)
            self.lbl_quality_val.setText(f"{opts.jpeg_quality}%")
            self.chk_grayscale.setChecked(opts.grayscale)
            self.chk_subset_fonts.setChecked(opts.subset_fonts)
            self.chk_strip_metadata.setChecked(opts.strip_metadata)
            self._update_image_controls_enabled()
        finally:
            self._syncing_controls = False
        self._invalidate_cache()

    def _on_preset_toggled(self, preset: CompressionPreset, checked: bool) -> None:
        if not checked or self._syncing_controls:
            return
        if preset != CompressionPreset.CUSTOM:
            self._apply_preset_to_controls(preset)
        else:
            self._invalidate_cache()

    def _on_quality_changed(self, value: int) -> None:
        self.lbl_quality_val.setText(f"{value}%")
        self._on_custom_control_changed()

    def _on_custom_control_changed(self) -> None:
        if self._syncing_controls:
            return
        self._update_image_controls_enabled()
        if self.spin_dpi_threshold.value() < self.spin_dpi_target.value():
            self._syncing_controls = True
            self.spin_dpi_threshold.setValue(self.spin_dpi_target.value())
            self._syncing_controls = False

        if not self.rb_custom.isChecked():
            self._syncing_controls = True
            self.rb_custom.setChecked(True)
            self._syncing_controls = False
        self._invalidate_cache()

    def _update_image_controls_enabled(self) -> None:
        img_on = self.chk_downsample.isChecked()
        self.spin_dpi_target.setEnabled(img_on)
        self.spin_dpi_threshold.setEnabled(img_on)
        self.slider_quality.setEnabled(img_on)
        self.lbl_quality_val.setEnabled(img_on)

    def current_options(self) -> CompressionOptions:
        """Build a CompressionOptions snapshot from the dialog's current controls."""
        if self.rb_lossless.isChecked():
            preset = CompressionPreset.LOSSLESS
        elif self.rb_balanced.isChecked():
            preset = CompressionPreset.BALANCED
        elif self.rb_maximum.isChecked():
            preset = CompressionPreset.MAXIMUM
        else:
            preset = CompressionPreset.CUSTOM

        strip_meta = self.chk_strip_metadata.isChecked()
        strip_thumbs = strip_meta or preset in (
            CompressionPreset.BALANCED,
            CompressionPreset.MAXIMUM,
        )
        return CompressionOptions(
            preset=preset,
            downsample_images=self.chk_downsample.isChecked(),
            dpi_threshold=max(
                self.spin_dpi_target.value(), self.spin_dpi_threshold.value()
            ),
            dpi_target=self.spin_dpi_target.value(),
            jpeg_quality=self.slider_quality.value(),
            grayscale=self.chk_grayscale.isChecked(),
            subset_fonts=self.chk_subset_fonts.isChecked(),
            strip_thumbnails=strip_thumbs,
            strip_metadata=strip_meta,
        )

    def _invalidate_cache(self) -> None:
        self._cached_options = None
        self._cached_result = None
        self.lbl_preview_status.setText(
            "Settings updated. Click 'Preview Compressed Size' or 'Compress & Save As...'."
        )

    # ------------------------------------------------------------------
    # Background Compression Execution & Save Flow
    # ------------------------------------------------------------------
    def _set_busy(self, busy: bool, message: str = "") -> None:
        self.progress_bar.setVisible(busy)
        self.btn_preview.setEnabled(not busy)
        self.btn_save.setEnabled(not busy)
        self.options_group.setEnabled(not busy)
        for btn in self.preset_btn_group.buttons():
            btn.setEnabled(not busy)
        if message:
            self.lbl_preview_status.setText(message)

    def start_preview_compression(self) -> None:
        """Run compression in a background thread to preview the exact resulting size."""
        self._save_after_compression = False
        self._run_worker(self.current_options())

    def _on_compress_and_save_clicked(self) -> None:
        opts = self.current_options()
        if self._cached_result is not None and self._cached_options == opts:
            self._prompt_and_save(self._cached_result)
            return
        self._save_after_compression = True
        self._run_worker(opts)

    def _run_worker(self, options: CompressionOptions) -> None:
        if self._worker is not None and self._worker.isRunning():
            return
        self._set_busy(True, "Compressing PDF document...")
        worker = _CompressionWorker(self.controller.pdf_bytes, options, parent=self)
        self._worker = worker
        worker.finishedResult.connect(
            lambda res, o=options: self._on_worker_finished(o, res)
        )
        worker.failed.connect(self._on_worker_failed)
        worker.start()

    def _on_worker_finished(
        self,
        options: CompressionOptions,
        result: CompressionResult,
    ) -> None:
        self._cached_options = options
        self._cached_result = result
        self._set_busy(False)

        orig_str = format_byte_size(result.original_size)
        comp_str = format_byte_size(result.compressed_size)
        if result.used_original_fallback or result.saved_bytes == 0:
            self.lbl_preview_status.setText(
                f"<b>{orig_str} → {comp_str}</b> (Document is already well-optimized)"
            )
        else:
            saved_str = format_byte_size(result.saved_bytes)
            self.lbl_preview_status.setText(
                f"<b>{orig_str} → {comp_str}</b> &nbsp; "
                f"(Saved {saved_str}, <b>-{result.reduction_percent:.1f}%</b>)"
            )

        if self._save_after_compression:
            self._save_after_compression = False
            self._prompt_and_save(result)

    def _on_worker_failed(self, error_msg: str) -> None:
        self._save_after_compression = False
        self._set_busy(False, f"Compression failed: {error_msg}")
        QMessageBox.critical(
            self,
            "Compression Error",
            f"Could not compress this PDF document:\n{error_msg}",
        )

    def _prompt_and_save(self, result: CompressionResult) -> None:
        suggested = self.controller.suggested_compressed_save_path()
        out_path, _ = QFileDialog.getSaveFileName(
            self,
            "Save Compressed PDF As",
            suggested,
            "PDF Documents (*.pdf)",
        )
        if not out_path:
            return
        try:
            final_path = self.controller.save_compressed_bytes(
                result.compressed_bytes,
                out_path,
            )
        except Exception as exc:
            QMessageBox.critical(
                self,
                "Save Error",
                f"Failed to save compressed PDF:\n{exc}",
            )
            return

        self.saved_path = final_path
        self.saved_result = result
        self.open_in_new_tab = self.chk_open_new_tab.isChecked()
        self.accept()

    def reject(self) -> None:
        if self._worker is not None and self._worker.isRunning():
            self._worker.wait(5000)
        super().reject()
