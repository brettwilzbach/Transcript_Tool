# Universal Transcript Tool

A Windows desktop app that transcribes audio and video from multiple sources:

- **YouTube** - Download existing captions or transcribe audio
- **Podcasts** - Browse RSS feeds and batch-transcribe episodes
- **Audio files** - Transcribe local MP3, WAV, M4A, FLAC, OGG, WMA, AAC files
- **Audio URLs** - Download and transcribe audio from direct links
- **1000+ websites** - Anything supported by yt-dlp

Uses [OpenAI Whisper](https://github.com/openai/whisper) for audio-to-text transcription.

## Prerequisites

- **Windows 10/11**
- **Python 3.10+** - Download from [python.org](https://www.python.org/downloads/). Make sure to check **"Add Python to PATH"** during installation.

## Installation

1. Download or clone this repository
2. Double-click **`setup.bat`** to install dependencies
3. Double-click **`TranscriptTool.bat`** to launch the tool

## Usage

The tool has a **Smart Paste** tab that auto-detects what you paste:
- YouTube URLs
- Apple Podcasts links
- Podcast RSS feeds
- Direct audio file URLs

Just paste a URL and click **Go**.

All transcripts are saved to `Desktop\Transcripts`.

## Whisper Model Sizes

| Model | Speed | Accuracy | First-run Download |
|-------|-------|----------|-------------------|
| tiny | Fastest | Basic | ~75 MB |
| base | Fast | Good | ~140 MB |
| small | Medium | Better | ~460 MB |
| medium | Slow | Great | ~1.5 GB |
| large | Slowest | Best | ~3 GB |

The default model is **base** (good balance of speed and accuracy). The model downloads automatically on first use.
