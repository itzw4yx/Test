<div align="center">

# Photo Founder

**Dual-Mode AI Media Discovery, Semantic Local Indexer & Built-in Studio Editor**

[![Python](https://shields.io)](https://python.org)
[![PySide6](https://shields.io)](https://qt.io)
[![AI Engine](https://shields.io)](https://huggingface.co)
[![License: MIT](https://shields.io)](LICENSE)

Search thousands of local files offline using natural language, discover high-resolution web media, stream or download videos, and edit photos with AI inside a hardware-accelerated dark glass interface.

[Key Features](#key-features) • [Screenshots](#screenshots) • [Installation](#installation) • [Offline AI Setup](#100-offline-ai-setup) • [Architecture](#architecture--privacy)

</div>

---

## Key Features

### Offline Semantic AI Search
- **Natural Language Queries:** Locate local images, GIFs, and videos by describing their visual content (e.g., *"dark neon car"*, *"minimalist monochrome wallpaper"*, *"sunset horizon"*) powered by OpenAI's **CLIP (`ViT-B-32`)**.
- **High-Speed SQLite Indexing:** Utilizes WAL-mode SQLite (`media_index.db`) and fast thumbnail pre-processing to index large media libraries with minimal memory overhead.

### Multi-Source Online Search & Embedded Player
- **Targeted Web Discovery:** Search across the web or restrict queries to specific domains such as `pinterest.com` or `youtube.com`.
- **Frameless Media Modal:** Stream YouTube links and local MP4/WEBM/MOV files inside a blur-backed modal player with fade-in overlay controls and background multi-resolution downloading (`1080p`, `720p`, `480p`) via `yt-dlp`.

### AI & Studio Photo Editor
- **One-Click AI Background Removal:** Powered by `rembg` (`u2net`) with smart high-resolution alpha mask scaling to prevent memory spikes on ultra-HD assets.
- **2x / 4x Smart Upscaling:** Lanczos resampling combined with Unsharp Mask filtering and a non-blocking glass spinner overlay.
- **Studio Adjustments:** Real-time Brightness, Contrast, 90-degree Rotation, B&W conversion, and lossless PNG export.

### Custom UI & Fluid Motion System
- **Frameless Dark Glass Interface:** Custom window chrome featuring staggered tile page transitions and liquid wave progress indicators.
- **Dedicated Workspace Modes:** Switch seamlessly between **Photo**, **Video**, and **Profile / Banner (1:1 & Wide)** modes with automatic resolution (`720p`, `1080p`, `2K/4K`) and aspect-ratio filtering.

---

## Screenshots

| Workspace Mode Selector | AI Search & Media Grid | Built-in AI Studio Editor |
| :---: | :---: | :---: |
| ![Mode Selector](assets/preview_modes.png) | ![Main Grid](assets/preview_search.png) | ![Studio Editor](assets/preview_editor.png) |

---

## Installation

### 1. Clone the Repository
```bash
git clone https://github.com
cd Photo-Founder
```

### 2. Create a Virtual Environment (Recommended)
```bash
python -m venv venv
# Windows:
venv\Scripts\activate
# macOS / Linux:
source venv/bin/activate
```

### 3. Install Dependencies
```bash
pip install PySide6 pillow sentence-transformers torch numpy requests rembg onnxruntime duckduckgo-search yt-dlp
```

### 4. Launch the Application
```bash
python app.py
```

---

## 100% Offline AI Setup

By default, the CLIP model is cached automatically on your first search. To bundle the model locally for strict air-gapped environments, run this command once:

```bash
python -c "from sentence_transformers import SentenceTransformer; m = SentenceTransformer('clip-ViT-B-32'); m.save('./local_model')"
```

When `./local_model` is detected in the root directory, **Photo Founder** automatically enforces offline execution (`HF_HUB_OFFLINE=1`).

---

## Architecture & Privacy

- **Local & Portable:** Zero telemetry, zero hardcoded user paths, and zero cloud uploads. All user settings, SQLite vector indexes, and crash diagnostics are stored dynamically inside your OS user data directory (`%LOCALAPPDATA%\PhotoFounder` on Windows).
- **Non-Blocking Multi-Threading:** All intensive operations—AI indexing, semantic vector scoring, web scraping, stream resolution, background removal, and upscaling—execute on isolated `QThread` workers to keep the interface responsive.

---

## Contributing

Contributions, issue reports, and feature requests are welcome. Feel free to fork the repository and submit a Pull Request.

## License

Distributed under the **MIT License**. See `LICENSE` for more information.
