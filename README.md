# MePDF — Modern PDF Editor (PySide6 + PyMuPDF + pikepdf)

**MePDF** is a clean, Adobe Acrobat-inspired desktop PDF editor built with Python and **PySide6**.

## Features

- **Multi-Tab Document Workspace**: Open and edit multiple PDF documents simultaneously in tabs, each with independent Undo/Redo history (`Ctrl+Z` / `Ctrl+Y`).
- **Continuous & Single-Page Views**: Switch effortlessly between Continuous Vertical Scroll and Single-Page View.
- **Live Dark & Light Theme Toggle**: Switch between a sleek Dark Theme and a crisp Light Theme (`Ctrl+T` or the toolbar toggle button).
- **Smart Text-Snap Highlighter & Sticky Notes (`PyMuPDF`)**:
  - **Smart Highlight**: Automatically snaps to PDF word/line quads when dragging across text, or falls back to an area highlight on scanned images.
  - **Sticky Notes**: Click anywhere on a page to place a comment icon; view, edit, or delete notes from the canvas or the left **Notes** sidebar.
- **Visual E-Signatures + Local Signature Library (`PyMuPDF`)**:
  - Create signatures via **Draw** (freehand pad), **Type** (script fonts), or **Upload Image** (with automatic white-background removal).
  - Save signatures to your local library (`~/.mepdf/signatures/`) for 1-click reuse.
  - Drag and resize the signature box interactively on any PDF page before stamping.
- **Two-Step Permanent Redaction & Metadata Sanitization (`PyMuPDF` + `pikepdf`)**:
  - Mark areas or search matches (`Search & Redact`) for redaction with customizable fill color and overlay text.
  - Click **Apply Redactions Permanently** to scrub underlying text, vector paths, and image pixels, with an option to sanitize document `/Info` and XMP metadata.
  - Automatically prompts **Save As (`<name>_redacted.pdf`)** after applying redactions to protect your original source file.
- **Page Management & AES-256 Encryption (`pikepdf`)**:
  - Reorder pages via drag-and-drop in the left **Pages** sidebar or the multi-column **Organize Pages Grid** dialog.
  - Rotate (`±90°`), delete, insert blank pages, **Merge** multiple PDFs, and **Split / Extract** pages by range or every $N$ pages.
  - Protect PDFs with **256-bit AES encryption (`R=6`)**, user/owner passwords, and granular permissions.
- **Native PDF Printing & Print Preview (`QtPrintSupport` + `PyMuPDF`)**:
  - Print directly (`Ctrl+P`) or inspect pages with **Print Preview** before printing.
  - Supports printer selection, page ranges, current page, multiple copies/collation, reverse page order, grayscale mode, automatic portrait/landscape orientation per page, and mid-job cancellation.
- **PDF Document Compression (`PyMuPDF` + `pikepdf`)**:
  - Reduce PDF file size (`Ctrl+Shift+C` or toolbar **Compress**) with **Lossless**, **Balanced**, **Maximum**, or **Custom** settings (image DPI downsampling, JPEG quality, grayscale conversion, font subsetting, and optional metadata/thumbnail stripping).
  - Preview exact before/after file size savings asynchronously before saving to `<name>_compressed.pdf` (preserving AES-256 encryption if enabled).

## Setup & Running

```powershell
python -m venv .venv
.\.venv\Scripts\pip install -r requirements.txt
.\.venv\Scripts\python main.py
```

## Running Automated Tests

```powershell
.\.venv\Scripts\pytest -v
```

## Building Installers (Windows & macOS)

### Pre-Built Release Installers (GitHub Actions)
Pushing a version tag (e.g. `v1.0.1`) or running the **Build & Release Installers** workflow in [`.github/workflows/release.yml`](.github/workflows/release.yml) automatically builds and publishes:
- **Windows (x64)**:
  - `MePDF-Setup-1.0.1-win64.exe` (Inno Setup Wizard with automatic clean removal of prior MePDF versions before installing, license screen, shortcuts, optional `.pdf` file association, and uninstaller — while preserving saved signatures and settings)
  - `MePDF-Portable-1.0.1-win64.zip` (Standalone portable folder)
- **macOS (Apple Silicon & Intel)**:
  - `MePDF-1.0.1-macOS-arm64.dmg` (`MePDF.app` + `Applications` drag-and-drop shortcut)
  - `MePDF-1.0.1-macOS-x86_64.dmg` (`MePDF.app` + `Applications` drag-and-drop shortcut)

### Local Build Commands
- **Windows (PowerShell)**:
  ```powershell
  .\packaging\build_windows.ps1
  ```
- **macOS (Bash/Zsh)**:
  ```bash
  chmod +x packaging/build_macos.sh
  ./packaging/build_macos.sh
  ```

## License

Licensed under the **GNU Affero General Public License v3.0 (AGPL-3.0)** — see [LICENSE](LICENSE) for full details.
