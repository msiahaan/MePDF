# Microsoft Store Submission Playbook — MePDF (`1.0.2`)

This guide walks through registering for a free Microsoft Store developer account, binding MePDF's `.msix` package to your Partner Center App Identity, and completing every required Store Listing & Certification field.

---

## Step 1 — Create Your Free Microsoft Store Developer Account
1. Open **[https://storedeveloper.microsoft.com](https://storedeveloper.microsoft.com)** (using this guided portal waives the legacy individual developer onboarding fee).
2. Sign in with your personal **Microsoft Account** and select **Individual** developer type.
3. Complete identity verification (government-issued ID + selfie).
4. Once approved, open the **Microsoft Partner Center** dashboard -> **Apps and games**.

---

## Step 2 — Reserve `MePDF` & Retrieve Your Package Identity
1. In Partner Center, select **+ New product** -> **MSIX or PWA app**.
2. Reserve your app name (e.g., **`MePDF`** or `MePDF - PDF Editor` if `MePDF` is already taken globally).
3. Open **Product management** -> **Product Identity** (or *App identity*) and copy these three exact values:
   - **Package/Identity/Name** (e.g., `12345msiahaan.MePDF`)
   - **Package/Identity/Publisher** (e.g., `CN=XXXXXXXX-XXXX-XXXX-XXXX-XXXXXXXXXXXX`)
   - **Package/Properties/PublisherDisplayName** (your verified Partner Center publisher display name)

> **Important:** Do **not** upload an `.msix` built with the local defaults (`msiahaan.MePDF` / `CN=msiahaan`) — Partner Center will reject any `.msix` whose Identity does not match your reservation.

---

## Step 3 — Build the Store-Bound `.msix` (Unsigned)
Microsoft Store signs your `.msix` during ingestion, so build an **unsigned** `.msix` with your exact Partner Center values:

### Option A — Local PowerShell Build
```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File .\packaging\build_windows.ps1 `
  -MsixIdentityName "<YOUR_IDENTITY_NAME>" `
  -MsixPublisher "<YOUR_PUBLISHER_CN>" `
  -MsixPublisherDisplayName "<YOUR_PUBLISHER_DISPLAY_NAME>"
```
Output package: `dist\installers\MePDF-1.0.2-win64.msix`

### Option B — One-Click GitHub Actions Build
1. Go to GitHub -> **Actions** -> **Build & Release Installers (Windows & macOS)** -> **Run workflow**.
2. Choose branch `1.0.2` (or `main` once merged) and fill in `msix_identity_name`, `msix_publisher`, and `msix_publisher_display_name`.
3. Download the `MePDF-Windows-x64-Installers` artifact and extract `MePDF-1.0.2-win64.msix`.

---

## Step 4 — Optional Local Certification Check (Windows App Certification Kit)
Before uploading to Partner Center, you can run the Windows App Certification Kit (`appcert.exe`, included in the Windows 10/11 SDK) on an Administrator PowerShell prompt:

1. Build & temporarily sign a test MSIX locally (`-SignMsix`):
   ```powershell
   powershell -NoProfile -ExecutionPolicy Bypass -File .\packaging\build_windows.ps1 `
     -MsixIdentityName "<YOUR_IDENTITY_NAME>" `
     -MsixPublisher "<YOUR_PUBLISHER_CN>" `
     -MsixPublisherDisplayName "<YOUR_PUBLISHER_DISPLAY_NAME>" `
     -SignMsix
   ```
2. Install the package temporarily (Admin PowerShell, with Windows *Developer Mode* or sideloading enabled) and run WACK:
   ```powershell
   Add-AppxPackage .\dist\installers\MePDF-1.0.2-win64.msix -AllowUnsigned
   $pkg = (Get-AppxPackage "*MePDF*").PackageFullName
   & "C:\Program Files (x86)\Windows Kits\10\App Certification Kit\appcert.exe" test -packagefullname $pkg -reportoutputpath .\wack_report.xml
   ```
3. Remember to upload the **unsigned** `.msix` (without `-SignMsix`) to Partner Center.

---

## Step 5 — Partner Center Submission Fields (Copy-Paste Reference)

### Pricing & Availability
- **Pricing:** **Free (`$0.00`)** — open source under **AGPL-3.0** (`LICENSE`), all features unlocked with zero ads or in-app purchases.
- **Markets:** All available countries/regions.
- **Visibility:** Public (discoverable in Microsoft Store).

### Properties
- **Category:** **Productivity** -> Subcategory: **Utilities & tools** (or **Office & productivity**)
- **Privacy Policy URL:**
  - `https://github.com/msiahaan/MePDF/blob/main/PRIVACY.md` *(make sure branch `1.0.2` is merged into `main`, or use `.../blob/1.0.2/PRIVACY.md` until merged)*
- **Support Contact / Website:** `https://github.com/msiahaan/MePDF/issues`
- **Copyright / License Terms:** `Licensed under GNU Affero General Public License v3.0 (AGPL-3.0) — https://github.com/msiahaan/MePDF/blob/main/LICENSE`

### Age Ratings
- Answer **No** to all content descriptors (no user-generated public feeds, no purchases, no location sharing, no violence/adult content).
- Expected rating: **Everyone / Ages 3+**.

### Packages & Restricted Capability (`runFullTrust`)
- Upload `MePDF-1.0.2-win64.msix` (`x64`, Windows Desktop MinVersion `10.0.17763.0`).
- Partner Center will display an expected notice for the **`runFullTrust`** capability. Paste this justification under **Submission options -> Restricted capabilities**:
  > `MePDF is an offline desktop PDF editor packaged via Windows Desktop Bridge (MSIX) using Python and PySide6. It requires runFullTrust solely to render and edit user-selected local PDF files via native Windows file open/save dialogs, handle .pdf file associations, save reusable signature PNGs locally, and print PDFs through installed local Windows printers. MePDF contains no telemetry and makes zero network connections.`

### Store Listing (en-US)
- **Short Description (200 chars):**
  > `Fast, 100% offline PDF editor to view, highlight, sign, watermark, organize, compress, redact, print, and AES-256 encrypt PDF documents.`
- **Full Description:**
  > `MePDF is a clean, offline desktop PDF editor built for everyday document workflows—with zero cloud uploads, zero accounts, and zero telemetry.`
  >
  > `KEY FEATURES:`
  > `• Multi-Tab PDF Workspace: Open and edit multiple PDFs side-by-side with per-tab Undo/Redo (Ctrl+Z / Ctrl+Y), Continuous & Single-Page views, and Dark/Light themes.`
  > `• Smart Highlighter & Sticky Notes: Drag across lines for word-snapped highlights (or region highlights on scanned pages) and attach editable review notes.`
  > `• Visual E-Signatures: Draw, type, or upload signature images with automatic white-background cleanup, local reuse library, and interactive drag-and-resize placement.`
  > `• PDF Watermarking (Text & Image/Logo): Add customizable text or transparent logos with adjustable opacity, rotation, tile grids, In-Front/Behind layering, custom page ranges, and live WYSIWYG preview.`
  > `• Two-Step Permanent Redaction: Search or draw redaction boxes and permanently scrub underlying text, vector paths, pixels, and metadata.`
  > `• Page Organizer & Security: Reorder pages, rotate, delete, insert blank pages, merge or split PDFs, compress file sizes with live savings preview, print with Print Preview, and protect files with 256-bit AES encryption.`
- **What's New in Version 1.0.2:**
  > `- New: PDF Watermarking (Text & Image/Logo) with opacity, rotation, tiling grid, layer order, page ranges, and live WYSIWYG preview.`
  > `- New: Quick "Add Watermark..." button in the right-hand Inspector panel and live preview apply button.`
  > `- Improved: Compact screen layout and native Windows MSIX packaging with .pdf file association.`
- **Search Terms (up to 7):**
  `pdf editor`, `pdf reader`, `pdf watermark`, `sign pdf`, `redact pdf`, `compress pdf`, `merge pdf`

### Store Visual Assets (`packaging/windows/store_assets/`)
Upload the pre-generated files directly from `packaging/windows/store_assets/`:
- **Store Logo (300×300 PNG):** `StoreListingLogo-300x300.png`
- **Desktop Screenshots (1920×1080 PNG):**
  1. `01_workspace_dark.png` — *Multi-tab PDF editor with Dark Mode, annotations, watermark & Inspector panel*
  2. `02_watermark_preview.png` — *Text & Image Watermark designer with live WYSIWYG preview*
  3. `03_workspace_light.png` — *Crisp Light Mode workspace with Sticky Notes & saved E-Signatures*
  4. `04_organize_pages.png` — *Visual Page Organizer grid to reorder, rotate, merge, and split PDFs*
  5. `05_compress_pdf.png` — *PDF Compression presets with real-time file size savings preview*
