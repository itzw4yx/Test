# Photo Founder

Fast local AI media indexer, online web search tool, and built-in studio editor built with Python and PySide6.

## Features

- **Offline Local AI Search:** Indexes thousands of local images, GIFs, and videos using OpenAI CLIP (`ViT-B-32`) for sub-second semantic search.
- **Online Web & Video Search:** Search images across custom domains or stream and download YouTube videos directly inside the app.
- **Aspect & Resolution Filtering:** Filter results by minimum resolution (720p, 1080p, 2K/4K) and aspect ratios (1:1 Profile, Wide Banner).
- **Built-in Studio Editor:** AI background removal (`rembg`), 2x/4x Lanczos upscaling, brightness/contrast adjustments, and lossless PNG export.

## Installation

1. Clone the repository:
```bash
git clone https://github.com
cd Test
```

2. Install dependencies:
```bash
pip install PySide6 pillow sentence-transformers torch numpy requests rembg onnxruntime duckduckgo-search yt-dlp
```

3. (Optional) Download the AI model for 100% offline usage:
```bash
python -c "from sentence_transformers import SentenceTransformer; m = SentenceTransformer('clip-ViT-B-32'); m.save('./local_model')"
```

## Usage

Run the application:
```bash
python app.py
```
