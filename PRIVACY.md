# Privacy Policy — MePDF

**Effective Date:** December 11, 2026  
**Application:** MePDF (Desktop PDF Editor)  
**Publisher / Maintainer:** msiahaan ([https://github.com/msiahaan/MePDF](https://github.com/msiahaan/MePDF))

## 1. Overview
MePDF is a **100% offline desktop application** for viewing, highlighting, annotating, signing, watermarking, organizing, compressing, redacting, and encrypting PDF documents on your local device. We respect your privacy and do not collect, transmit, sell, or share any personal data or document contents.

## 2. Data Collection & Telemetry
- **No Telemetry or Analytics:** MePDF does not include advertising SDKs, crash-reporting trackers, usage telemetry, or behavioral analytics.
- **No Cloud Uploads:** All PDF rendering, editing, watermarking, redaction, compression, and encryption happen entirely on your local computer (`PyMuPDF`, `pikepdf`, `Pillow`, and `PySide6`). Your documents are never sent over the internet.

## 3. Local Storage on Your Device
MePDF stores only minimal local application data on your device so your preferences and reusable assets work between sessions:
- **Saved E-Signatures:** Signatures you explicitly choose to save are stored locally in your user directory (`~/.mepdf/signatures/`).
- **UI Preferences:** Theme selection (Dark/Light mode) and window preferences are stored locally via standard OS application settings (`QSettings`).

You may delete these local files at any time. Uninstalling MePDF does not automatically transmit any data off your device.

## 4. Document Security Features
- **Permanent Redaction:** When you apply redactions, MePDF removes underlying text, vector graphics, and image content from the saved output PDF (`_redacted.pdf`).
- **AES-256 Encryption:** Document passwords you configure are used solely to encrypt your local PDF files using standard 256-bit AES encryption. Passwords are never stored or transmitted by MePDF.

## 5. Permissions
When distributed via Microsoft Store (MSIX Desktop Bridge), MePDF requests the standard `runFullTrust` capability solely to open and save local PDF and image files chosen by you through native Windows file dialogs and Windows `.pdf` file associations, and to print documents using installed local printers.

## 6. Contact & Support
If you have any questions about this Privacy Policy or MePDF, please open an issue or contact the maintainer at:  
[https://github.com/msiahaan/MePDF/issues](https://github.com/msiahaan/MePDF/issues)
