# VafaSoft Image Optimizer Pro

![Version](https://img.shields.io/badge/version-v2.5.0%20Pro-0284C7?style=for-the-badge)
![License](https://img.shields.io/badge/license-100%25%20Freeware-10B981?style=for-the-badge)
![Platform](https://img.shields.io/badge/platform-Windows%2010%2F11%20(x64)-334155?style=for-the-badge)
![UI](https://img.shields.io/badge/UI-PySide6%20(Qt%206)%20%7C%20EN%20%2F%20FA-6366F1?style=for-the-badge)
![Shell Extension](https://img.shields.io/badge/Shell%20Extension-C%2B%2B%20COM%20DLL-D97706?style=for-the-badge)

**VafaSoft Image Optimizer Pro** (`v2.5.0 Pro Edition`) is a **completely free**, high-performance desktop and CLI image compression and optimization suite for Windows. Built with Python, PySide6 (Qt 6), and a native 64-bit C++ COM Shell Extension, it combines a perceptually lossless SSIM auto-optimization engine (inspired by JpegMini) with an advanced custom/target-size pipeline, an image-anchored split-screen comparison canvas, multi-threaded batch processing, persistent lifetime savings statistics, and seamless right-click integration in **Windows File Explorer** and **GPSoft Directory Opus**.

> **100% Freeware — No subscriptions, no watermarks, no file limits.**  
> If this software saves you time or disk space, consider supporting the developer via cryptocurrency below.

---

## Key Features

### Dual Compression Engine (`VafaSoft_Image_Optimizer/core/compressor.py`)
- **Mode 1 — Perceptually Lossless Auto-Optimization (SSIM):**
  - Performs binary search across JPEG quality levels (`min_quality` to `max_quality`, default `65–96`) evaluating global luminance SSIM, 5th-percentile local SSIM (`local_p5_ssim`), and chrominance (`Cb/Cr`) SSIM across multi-region crops.
  - Uses edge-density-based automatic chroma subsampling (`4:4:4` for sharp UI/text/textures, `4:2:0` for smooth photographs).
  - Enforces a non-destructive size guarantee that preserves already-optimal JPEGs without degrading quality.
  - Automatically switches to Mode 2 for 8-bit Indexed Color (`P`), 1-bit Monochrome (`1`), and `.psd` files.
- **Mode 2 — Advanced Custom & Guaranteed Target-Size Compression:**
  - Supports **JPEG**, **WebP**, and **PNG** (with lossy adaptive palette quantization and alpha transparency preservation) with fine-grained quality control (`1–100`).
  - **Guaranteed Target Size (KB):** Searches for the maximum full-resolution quality under the requested KB cap first, then applies smart downscaling only if needed to meet strict file size budgets.
  - **Pre-Compression Enhancements & Resizing:** Adjustable brightness, contrast, sharpness, one-click **Best Auto** histogram/acutance optimization, and smart resizing (`max_edge`, `exact`, `percentage`) with Lanczos, Bicubic, Bilinear, or Nearest-Neighbor resampling.

### Multi-Format Unified Image Loader (`VafaSoft_Image_Optimizer/core/image_loader.py`)
- Supports **`.jpg`**, **`.jpeg`**, **`.png`**, **`.webp`**, **`.bmp`**, **`.tif`**, **`.tiff`**, **`.pcx`**, **`.gif`**, and layered Adobe Photoshop **`.psd`** files (via `psd-tools`).
- Automatically corrects EXIF orientation, flattens alpha channels onto a configurable matte color when exporting to JPEG, and normalizes Indexed-8 (`P`), 1-bit Monochrome (`1`), CMYK, and Grayscale (`L`) images.

### Image-Anchored Split-Screen Preview (`VafaSoft_Image_Optimizer/ui/preview_widget.py`)
- Interactive **Before / After** draggable curtain divider anchored in **image space**, keeping the split boundary locked to the same image pixel column while zooming and panning.
- Viewport-clamped cursor-centered zoom and pan, **1:1** / **Fit-to-Screen** controls, crisp nearest-neighbor zoom rendering for indexed/pixel-art images, checkerboard transparency backdrop, double-click canvas import, and centered processing overlay.
- Non-blocking asynchronous preview rendering via `QThreadPool` with debounced selection (`90 ms`) and stale-worker cancellation.

### Multi-Threaded Batch Queue & Lifetime Statistics
- Drag-and-drop files or folders anywhere onto the window (with optional recursive subfolder scanning), instant search/filter box, duplicate filtering, asynchronous thumbnails, and flexible output strategies (`source_suffix`, `custom_folder`, or `overwrite` with optional `.bak` backup).
- **Persistent Lifetime Stats (`core/stats_manager.py`):** Thread-safe, atomic tracking in `stats.dat` across both GUI and headless CLI runs, displaying session and total freed storage in the status bar with clickable unit cycling (`Auto / KB / MB / GB / TB`).

### Native C++ COM Shell Extension (`ContectMenu-Project/VafaSoftShellExt64.dll`)
- Cascading right-click **VafaSoft Image Optimizer** submenu natively implemented as a 64-bit C++ COM `IContextMenu` + `IShellExtInit` DLL for **Windows File Explorer** (classic and modern) and **GPSoft Directory Opus**.
- Dynamically reads user-configured profiles from `config/context_menu.json`, displays crisp custom menu icons, filters unsupported formats (`IsSupportedImageFile`), and automatically hides Mode 1 presets for `.psd`, `.gif`, and `.pcx`.
- Uses `QLocalServer` / `QLocalSocket` single-instance IPC so multi-file selections open together in a single GUI window or run silently via a single floating tray progress toast (`FloatingToastNotification`).

### Bilingual Interface, Themes & Portable Presets
- Live language switching between **English (LTR)** and **Persian (RTL)** with BiDi LTR protection, Jalali calendar support, and English numeral enforcement in numeric controls.
- Modern **Dark Charcoal** and clean **Light** themes, Undo/Redo settings history, portable `config/settings.toml`, and 10 built-in `.toml` compression profiles (plus create, delete, import, and export support).

---

## Built-in Profiles

| Profile ID | Description / Best Use Case |
| :--- | :--- |
| `jpegmini_auto` | Mode 1 perceptually lossless SSIM auto-optimization (`65–96` quality) |
| `archival_hq` | High-fidelity archival compression preserving maximum visual detail |
| `web_balanced` | Balanced quality and file size for web publishing |
| `telegram_fast` | Fast compact output tailored for messengers and social sharing |
| `under_200kb` | Guaranteed output file size under `200 KB` |
| `under_500kb` | Guaranteed output file size under `500 KB` |
| `resize_50_percent` | Downscales dimensions to `50%` with balanced compression |
| `resize_50_under_200kb` | Resizes to `50%` and enforces `< 200 KB` file size cap |
| `resize_50_under_500kb` | Resizes to `50%` and enforces `< 500 KB` file size cap |
| `png_compact` | Optimized PNG output with smart adaptive palette quantization |

---

## Installation & Usage

### Option 1: Windows Installer (Recommended)
Download and run the 64-bit Inno Setup installer:
```text
Setup-Inno/Output/VafaSoft_Image_Optimizer_Pro_Setup_v2.5.0.exe
```
The installer supports both **English** and **Persian** setup wizards, grants write permissions for portable configuration (`settings.toml`, custom profiles, `stats.dat`), and pre-registers `VafaSoftShellExt64.dll` in `HKLM` so Windows File Explorer and Directory Opus right-click menus work immediately.

### Option 2: Run from Source
**Prerequisites:** Python 3.11+ (Windows 10/11 x64 recommended for Shell Extension features; core GUI/CLI works cross-platform).

```bash
pip install -r requirements.txt
python main.py
```

Open specific files or folders directly in the GUI:
```bash
python VafaSoft_Image_Optimizer/main.py --open path/to/image1.jpg path/to/folder
```

Run headless batch compression with a profile preset:
```bash
python VafaSoft_Image_Optimizer/main.py --profile under_200kb path/to/image.jpg
```

### Option 3: Build from Source
- **Compile C++ COM Shell Extension (`VafaSoftShellExt64.dll`):** Run `ContectMenu-Project\build_dll.bat` (uses MSVC Build Tools / Visual Studio x64).
- **Backup & Build Standalone Executables (PyInstaller / Nuitka):** Run `build_and_backup.bat`.
- **Build Windows Installer:** Run `Setup-Inno\build_setup.bat` (requires Inno Setup 7).
- **Run Offscreen GUI & CLI Tests:**
  ```bash
  python test_gui_and_cli.py
  ```

---

## Project Structure

```text
Jpeg Compress/
├── main.py                                    # Root launcher script
├── requirements.txt                           # Python dependencies
├── build_and_backup.bat                       # Backup ZIP + PyInstaller OneFile + Nuitka Standalone builder
├── VafaSoft_Image_Optimizer.spec              # PyInstaller build specification
├── test_gui_and_cli.py                        # Offscreen GUI & headless CLI integration tests
├── ContectMenu-Project/                       # Native 64-bit C++ COM Shell Extension
│   ├── VafaSoftShellExt.cpp                   # IContextMenu + IShellExtInit implementation
│   ├── VafaSoftShellExt.def                   # DLL exports
│   └── build_dll.bat                          # MSVC x64 compiler script
├── Setup-Inno/                                # Windows Installer (Inno Setup 7)
│   ├── VafaSoft_Setup.iss                     # Installer & HKLM COM registry script
│   ├── InfoBefore_en.rtf / InfoBefore_fa.rtf  # Pre-install info (EN / FA)
│   ├── Persian.isl                            # Persian installer translation
│   └── build_setup.bat                        # Installer build script
├── github/                                    # GitHub publishing documentation
│   ├── README.md                              # English GitHub README
│   └── index.html                             # Standalone HTML showcase page
└── VafaSoft_Image_Optimizer/
    ├── main.py                                # App entry point, single-instance IPC, CLI, FloatingToastNotification
    ├── requirements.txt                       # Package dependencies
    ├── stats.dat                              # Persistent lifetime savings data
    ├── assets/                                # App icon (.ico/.png), toolbar icons, VafaSoftShellExt64.dll
    ├── config/
    │   ├── settings.toml                      # Portable settings
    │   ├── context_menu.json                  # Dynamic right-click menu config for Shell Extension
    │   └── profiles/                          # Built-in & custom TOML profiles
    ├── core/                                  # Compressor, loader, batch worker, profiles, stats, registry sync
    ├── lang/                                  # English (en.toml) & Persian (fa.toml) translations
    └── ui/                                    # PySide6 main window, split preview, docks & dialogs
```

---

## Freeware & Support the Developer

**VafaSoft Image Optimizer Pro** is provided **100% free of charge**.  
If this tool has saved you time, storage, or bandwidth, your support helps fund future updates, new format support, and continued maintenance.

### Cryptocurrency Donations

> **Note:** Replace the default placeholder addresses below with your own wallet addresses before publishing.

| Cryptocurrency | Network | Wallet Address |
| :--- | :--- | :--- |
| **Bitcoin (BTC)** | Bitcoin Mainnet | `bc1qREPLACE_WITH_YOUR_BITCOIN_BTC_ADDRESS` |
| **Tether (USDT)** | TRC-20 (Tron) | `TREPLACE_WITH_YOUR_USDT_TRC20_ADDRESS` |
| **Tether (USDT)** | ERC-20 (Ethereum) | `0xREPLACE_WITH_YOUR_USDT_ERC20_ADDRESS` |
| **Ethereum (ETH)** | Ethereum Mainnet (ERC-20) | `0xREPLACE_WITH_YOUR_ETHEREUM_ETH_ADDRESS` |

---

## Developer & Contact

- **Developer:** Eng. Alireza Vafakhah
- **Website:** [https://VafaSoft.ir](https://VafaSoft.ir)
- **Email:** [AliReza.Vafakhah69@gmail.com](mailto:AliReza.Vafakhah69@gmail.com)
- **WhatsApp:** [+989132772836](https://wa.me/989132772836)
