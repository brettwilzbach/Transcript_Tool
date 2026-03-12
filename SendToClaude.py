import os
import re
import subprocess
import threading
import tkinter as tk
from tkinter import ttk, messagebox, filedialog
import tempfile
import urllib.request
import urllib.error

# Destination folder for all transcripts
DEST_FOLDER = os.path.join(os.path.expanduser("~"), "Desktop", "Transcripts")

# Whisper model options
WHISPER_MODELS = ["tiny", "base", "small", "medium", "large"]
DEFAULT_MODEL = "base"

# Global whisper model cache
_whisper_model = None
_whisper_model_name = None

def transcribe_audio(audio_path, model_name="base", log_callback=None):
    """Transcribe audio file using Whisper."""
    try:
        import whisper
    except ImportError:
        raise ImportError("Whisper not installed. Run: pip install openai-whisper")

    if log_callback:
        try:
            log_callback(f"Loading Whisper model '{model_name}'...\n")
        except:
            pass

    model = whisper.load_model(model_name)

    if model is None:
        raise RuntimeError("Failed to load Whisper model")

    if log_callback:
        try:
            log_callback(f"Model loaded. Transcribing: {os.path.basename(audio_path)}\n")
            log_callback("This may take a few minutes depending on audio length...\n")
        except:
            pass

    result = model.transcribe(audio_path)

    if result is None:
        raise RuntimeError("Whisper transcription returned None")

    text = result.get("text", "")
    if not text:
        raise RuntimeError("Whisper transcription returned empty text")

    return text

def save_transcript(text, filename, log_callback=None):
    """Save transcript text to destination folder."""
    os.makedirs(DEST_FOLDER, exist_ok=True)
    # Clean filename
    safe_name = re.sub(r'[<>:"/\\|?*]', '_', filename)
    if not safe_name.endswith('.txt'):
        safe_name += '.txt'
    filepath = os.path.join(DEST_FOLDER, safe_name)

    with open(filepath, 'w', encoding='utf-8') as f:
        f.write(text)

    if log_callback:
        log_callback(f"Saved to: {filepath}\n")
    return filepath

# ============================================
# Smart Paste - URL Detection and Processing
# ============================================
def detect_url_type(url):
    """Detect the type of URL and return processing method."""
    url_lower = url.lower()

    # YouTube
    if 'youtube.com' in url_lower or 'youtu.be' in url_lower:
        return 'youtube'

    # Apple Podcasts
    if 'podcasts.apple.com' in url_lower:
        return 'apple_podcasts'

    # Spotify (limited support)
    if 'spotify.com' in url_lower:
        return 'spotify'

    # Direct audio file
    audio_extensions = ['.mp3', '.wav', '.m4a', '.flac', '.ogg', '.aac', '.wma']
    for ext in audio_extensions:
        if ext in url_lower.split('?')[0]:
            return 'direct_audio'

    # RSS feed indicators
    if any(x in url_lower for x in ['/feed', '/rss', '.rss', '.xml', 'feed.', 'rss.']):
        return 'rss'

    # Default: try yt-dlp as it supports many sites
    return 'yt-dlp'

def extract_apple_podcast_rss(url, log_callback=None):
    """Extract RSS feed URL from Apple Podcasts page."""
    if log_callback:
        log_callback(f"Fetching Apple Podcasts page...\n")

    try:
        # Get the podcast ID from URL
        # Format: https://podcasts.apple.com/us/podcast/podcast-name/id1234567890
        match = re.search(r'/id(\d+)', url)
        if not match:
            raise ValueError("Could not find podcast ID in Apple Podcasts URL")

        podcast_id = match.group(1)

        # Use iTunes lookup API to get feed URL
        lookup_url = f"https://itunes.apple.com/lookup?id={podcast_id}&entity=podcast"
        if log_callback:
            log_callback(f"Looking up podcast ID: {podcast_id}\n")

        import json
        with urllib.request.urlopen(lookup_url, timeout=30) as response:
            data = json.loads(response.read().decode())

        if data.get('resultCount', 0) > 0:
            feed_url = data['results'][0].get('feedUrl')
            if feed_url:
                if log_callback:
                    log_callback(f"Found RSS feed: {feed_url}\n")
                return feed_url

        raise ValueError("Could not find RSS feed for this podcast")

    except Exception as e:
        raise ValueError(f"Failed to extract RSS from Apple Podcasts: {e}")

def download_with_ytdlp(url, log_callback=None):
    """Download audio using yt-dlp and return the file path."""
    if log_callback:
        log_callback(f"Attempting download with yt-dlp...\n")

    # Create temp directory for download
    temp_dir = tempfile.mkdtemp()
    output_template = os.path.join(temp_dir, "%(title)s.%(ext)s")

    cmd = [
        "yt-dlp",
        "-x",  # Extract audio
        "--audio-format", "mp3",
        "--audio-quality", "0",
        "-o", output_template,
        "--no-playlist",
        url
    ]

    proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)

    title = "download"
    for line in proc.stdout:
        if log_callback:
            log_callback(line)
        # Try to extract title from yt-dlp output
        if "[download] Destination:" in line:
            title = os.path.basename(line.split("Destination:")[-1].strip())
            title = os.path.splitext(title)[0]

    rc = proc.wait()
    if rc != 0:
        raise RuntimeError("yt-dlp failed to download audio")

    # Find the downloaded file
    for f in os.listdir(temp_dir):
        if f.endswith(('.mp3', '.m4a', '.wav', '.opus', '.webm')):
            return os.path.join(temp_dir, f), title

    raise RuntimeError("Could not find downloaded audio file")

def get_youtube_transcript(url, log_callback=None):
    """Try to get YouTube transcript, fall back to audio download + Whisper."""
    if log_callback:
        log_callback("Checking for YouTube captions...\n")

    # First try to get captions
    cmd = [
        "yt-dlp",
        "--no-playlist",
        "--write-auto-subs",
        "--sub-lang", "en",
        "--skip-download",
        "--sub-format", "vtt",
        "--print", "%(title)s",
        url
    ]

    proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, cwd=DEST_FOLDER)
    output = proc.communicate()[0]

    if proc.returncode == 0:
        # Check if VTT file was created
        for line in output.split('\n'):
            if line.strip() and not line.startswith('['):
                title = line.strip()
                vtt_path = os.path.join(DEST_FOLDER, f"{title}.en.vtt")
                if os.path.exists(vtt_path):
                    if log_callback:
                        log_callback(f"Found captions! Saved to: {vtt_path}\n")
                    return vtt_path, title, 'vtt'

    # No captions found, return None to trigger audio download
    if log_callback:
        log_callback("No captions found. Will download audio and transcribe...\n")
    return None, None, None

def run_smart_paste(url, model_name, transcribe_audio_flag, status_label, log_box, btn):
    """Process any URL intelligently."""
    temp_path = None
    temp_dir = None

    try:
        log_box.delete("1.0", tk.END)

        def log_callback(msg):
            log_box.insert(tk.END, msg)
            log_box.see(tk.END)

        url_type = detect_url_type(url)
        log_callback(f"Detected URL type: {url_type}\n\n")

        status_label.config(text=f"Processing ({url_type})...")

        # Handle based on URL type
        if url_type == 'youtube':
            os.makedirs(DEST_FOLDER, exist_ok=True)

            # Try captions first
            vtt_path, title, result_type = get_youtube_transcript(url, log_callback)

            if vtt_path and result_type == 'vtt':
                status_label.config(text="Captions saved!")
                messagebox.showinfo("Done", f"YouTube captions saved to:\n{vtt_path}")
                return

            # No captions - download audio and transcribe
            if transcribe_audio_flag:
                log_callback("\nDownloading audio for transcription...\n")
                temp_path, title = download_with_ytdlp(url, log_callback)
                temp_dir = os.path.dirname(temp_path)

                status_label.config(text="Transcribing...")
                text = transcribe_audio(temp_path, model_name, log_callback)
                save_transcript(text, title or "youtube_transcript", log_callback)

                status_label.config(text="Transcription complete!")
                messagebox.showinfo("Done", "Transcript saved to your Transcripts folder.")
            else:
                status_label.config(text="No captions available")
                messagebox.showwarning("No Captions", "This video has no captions. Enable 'Transcribe if no captions' to use Whisper.")

        elif url_type == 'apple_podcasts':
            # Extract RSS feed from Apple Podcasts
            rss_url = extract_apple_podcast_rss(url, log_callback)
            log_callback(f"\nTo transcribe episodes, use the Podcast RSS tab with this feed:\n{rss_url}\n")

            # Copy to clipboard if possible
            try:
                import pyperclip
                pyperclip.copy(rss_url)
                log_callback("\n(RSS URL copied to clipboard)\n")
            except:
                pass

            status_label.config(text="RSS feed found!")
            messagebox.showinfo("RSS Feed Found", f"Found RSS feed:\n{rss_url}\n\nUse the Podcast RSS tab to select episodes.")

        elif url_type == 'direct_audio':
            # Direct audio URL - download and transcribe
            status_label.config(text="Downloading audio...")
            temp_path = download_audio_url(url, log_callback)

            status_label.config(text="Transcribing...")
            text = transcribe_audio(temp_path, model_name, log_callback)

            url_name = url.split('/')[-1].split('?')[0]
            base_name = os.path.splitext(url_name)[0] or "audio_transcript"
            save_transcript(text, base_name, log_callback)

            status_label.config(text="Transcription complete!")
            messagebox.showinfo("Done", "Transcript saved to your Transcripts folder.")

        elif url_type == 'rss':
            # RSS feed - inform user to use RSS tab
            log_callback("This looks like an RSS feed.\n")
            log_callback("Use the Podcast RSS tab to browse and select episodes.\n")
            status_label.config(text="Use Podcast RSS tab")
            messagebox.showinfo("RSS Feed", "Use the Podcast RSS tab to browse episodes from this feed.")

        elif url_type == 'spotify':
            # Spotify - try yt-dlp but warn about limitations
            log_callback("Spotify detected. Support is limited...\n")
            try:
                temp_path, title = download_with_ytdlp(url, log_callback)
                temp_dir = os.path.dirname(temp_path)

                status_label.config(text="Transcribing...")
                text = transcribe_audio(temp_path, model_name, log_callback)
                save_transcript(text, title or "spotify_transcript", log_callback)

                status_label.config(text="Transcription complete!")
                messagebox.showinfo("Done", "Transcript saved to your Transcripts folder.")
            except Exception as e:
                log_callback(f"\nSpotify download failed: {e}\n")
                log_callback("Spotify podcasts often require premium or aren't available for download.\n")
                status_label.config(text="Spotify not supported")
                messagebox.showerror("Spotify Error", "Could not download from Spotify. Try finding the podcast's RSS feed instead.")

        else:  # yt-dlp fallback
            log_callback("Trying yt-dlp (supports 1000+ sites)...\n")
            try:
                temp_path, title = download_with_ytdlp(url, log_callback)
                temp_dir = os.path.dirname(temp_path)

                status_label.config(text="Transcribing...")
                text = transcribe_audio(temp_path, model_name, log_callback)
                save_transcript(text, title or "transcript", log_callback)

                status_label.config(text="Transcription complete!")
                messagebox.showinfo("Done", "Transcript saved to your Transcripts folder.")
            except Exception as e:
                log_callback(f"\nFailed: {e}\n")
                status_label.config(text="Failed")
                messagebox.showerror("Error", f"Could not process this URL:\n{e}")

    except Exception as e:
        status_label.config(text="Failed")
        log_box.insert(tk.END, f"\nError: {e}\n")
        messagebox.showerror("Error", str(e))

    finally:
        # Cleanup temp files
        if temp_path and os.path.exists(temp_path):
            try:
                os.remove(temp_path)
            except:
                pass
        if temp_dir and os.path.exists(temp_dir):
            try:
                os.rmdir(temp_dir)
            except:
                pass
        btn.config(state=tk.NORMAL)

def on_smart_paste_click(entry, model_var, transcribe_var, status_label, log_box, btn):
    """Handle Smart Paste button click."""
    url = entry.get().strip()
    if not url:
        messagebox.showwarning("Missing URL", "Paste a URL to process.")
        return
    btn.config(state=tk.DISABLED)
    threading.Thread(
        target=run_smart_paste,
        args=(url, model_var.get(), transcribe_var.get(), status_label, log_box, btn),
        daemon=True
    ).start()

# ============================================
# YouTube Tab Functions
# ============================================
def run_youtube_download(url, status_label, log_box, btn):
    """Download YouTube transcript using yt-dlp."""
    try:
        os.makedirs(DEST_FOLDER, exist_ok=True)
        status_label.config(text="Downloading transcript...")
        log_box.delete("1.0", tk.END)

        cmd = [
            "yt-dlp",
            "--no-playlist",
            "--write-auto-subs",
            "--sub-lang", "en",
            "--skip-download",
            "--sub-format", "vtt",
            "--output", os.path.join(DEST_FOLDER, "%(title)s.%(ext)s"),
            url
        ]

        proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)

        for line in proc.stdout:
            log_box.insert(tk.END, line)
            log_box.see(tk.END)

        rc = proc.wait()
        if rc != 0:
            status_label.config(text="Failed.")
            messagebox.showerror("Error", "yt-dlp failed. See log.")
            return

        status_label.config(text="Saved to Claude folder")
        messagebox.showinfo("Done", "Transcript saved to your Claude folder.")

    except FileNotFoundError:
        messagebox.showerror("Missing yt-dlp", "yt-dlp is not installed or not on PATH.")
    finally:
        btn.config(state=tk.NORMAL)

def on_youtube_click(entry, status_label, log_box, btn):
    """Handle YouTube download button click."""
    url = entry.get().strip()
    if not url:
        messagebox.showwarning("Missing URL", "Paste a YouTube URL.")
        return
    btn.config(state=tk.DISABLED)
    threading.Thread(target=run_youtube_download, args=(url, status_label, log_box, btn), daemon=True).start()

# ============================================
# Upload Audio Tab Functions
# ============================================
def run_upload_transcribe(filepath, model_name, status_label, log_box, btn):
    """Transcribe uploaded audio file."""
    try:
        status_label.config(text="Transcribing...")
        log_box.delete("1.0", tk.END)

        def log_callback(msg):
            log_box.insert(tk.END, msg)
            log_box.see(tk.END)

        log_callback(f"File: {filepath}\n")
        text = transcribe_audio(filepath, model_name, log_callback)

        # Use filename without extension as transcript name
        base_name = os.path.splitext(os.path.basename(filepath))[0]
        save_transcript(text, base_name, log_callback)

        status_label.config(text="Transcription complete!")
        messagebox.showinfo("Done", "Transcript saved to your Claude folder.")

    except ImportError as e:
        status_label.config(text="Error: Whisper not installed")
        messagebox.showerror("Missing Whisper", str(e))
    except Exception as e:
        status_label.config(text="Failed.")
        messagebox.showerror("Error", f"Transcription failed: {e}")
    finally:
        btn.config(state=tk.NORMAL)

def on_browse_click(file_label):
    """Open file browser for audio files."""
    filetypes = [
        ("Audio Files", "*.mp3 *.wav *.m4a *.flac *.ogg *.wma *.aac"),
        ("MP3", "*.mp3"),
        ("WAV", "*.wav"),
        ("All Files", "*.*")
    ]
    filepath = filedialog.askopenfilename(filetypes=filetypes)
    if filepath:
        file_label.config(text=filepath)
        file_label.filepath = filepath

def on_upload_transcribe_click(file_label, model_var, status_label, log_box, btn):
    """Handle upload transcribe button click."""
    filepath = getattr(file_label, 'filepath', None)
    if not filepath:
        messagebox.showwarning("No File", "Please select an audio file first.")
        return
    btn.config(state=tk.DISABLED)
    threading.Thread(
        target=run_upload_transcribe,
        args=(filepath, model_var.get(), status_label, log_box, btn),
        daemon=True
    ).start()

# ============================================
# Audio URL Tab Functions
# ============================================
def download_audio_url(url, log_callback=None):
    """Download audio from URL to temp file with robust handling."""
    import requests

    if log_callback:
        log_callback(f"Downloading: {url}\n")

    # Get file extension from URL or default to .mp3
    ext = os.path.splitext(url.split('?')[0])[1] or '.mp3'

    # Create temp file
    temp_file = tempfile.NamedTemporaryFile(delete=False, suffix=ext)
    temp_path = temp_file.name
    temp_file.close()

    try:
        # Stream download with timeout - timeout is per-chunk, not total
        response = requests.get(url, stream=True, timeout=60)
        response.raise_for_status()

        total_size = int(response.headers.get('content-length', 0))
        downloaded = 0
        chunk_size = 65536  # 64KB chunks for faster download
        last_percent = -1

        with open(temp_path, 'wb') as f:
            for chunk in response.iter_content(chunk_size=chunk_size):
                if chunk:
                    f.write(chunk)
                    downloaded += len(chunk)
                    if total_size > 0 and log_callback:
                        percent = int(downloaded * 100 / total_size)
                        # Only log when percent changes to reduce spam
                        if percent != last_percent:
                            mb_down = downloaded // 1024 // 1024
                            mb_total = total_size // 1024 // 1024
                            log_callback(f"Downloading: {percent}% ({mb_down}MB / {mb_total}MB)\n")
                            last_percent = percent

        if log_callback:
            log_callback("Download complete.\n")
        return temp_path

    except Exception as e:
        if os.path.exists(temp_path):
            os.remove(temp_path)
        raise e

def run_url_transcribe(url, model_name, status_label, log_box, btn):
    """Download and transcribe audio from URL."""
    temp_path = None
    try:
        status_label.config(text="Downloading...")
        log_box.delete("1.0", tk.END)

        def log_callback(msg):
            log_box.insert(tk.END, msg)
            log_box.see(tk.END)

        # Download audio
        temp_path = download_audio_url(url, log_callback)

        status_label.config(text="Transcribing...")
        text = transcribe_audio(temp_path, model_name, log_callback)

        # Generate filename from URL
        url_name = url.split('/')[-1].split('?')[0]
        base_name = os.path.splitext(url_name)[0] or "audio_transcript"
        save_transcript(text, base_name, log_callback)

        status_label.config(text="Transcription complete!")
        messagebox.showinfo("Done", "Transcript saved to your Claude folder.")

    except ImportError as e:
        status_label.config(text="Error: Whisper not installed")
        messagebox.showerror("Missing Whisper", str(e))
    except urllib.error.URLError as e:
        status_label.config(text="Download failed.")
        messagebox.showerror("Error", f"Could not download audio: {e}")
    except Exception as e:
        status_label.config(text="Failed.")
        messagebox.showerror("Error", f"Failed: {e}")
    finally:
        # Cleanup temp file
        if temp_path and os.path.exists(temp_path):
            try:
                os.remove(temp_path)
            except:
                pass
        btn.config(state=tk.NORMAL)

def on_url_transcribe_click(entry, model_var, status_label, log_box, btn):
    """Handle URL transcribe button click."""
    url = entry.get().strip()
    if not url:
        messagebox.showwarning("Missing URL", "Enter an audio URL.")
        return
    btn.config(state=tk.DISABLED)
    threading.Thread(
        target=run_url_transcribe,
        args=(url, model_var.get(), status_label, log_box, btn),
        daemon=True
    ).start()

# ============================================
# Podcast RSS Tab Functions
# ============================================
def parse_rss_feed(feed_url, log_callback=None):
    """Parse podcast RSS feed and return episodes."""
    try:
        import feedparser
    except ImportError:
        raise ImportError("feedparser not installed. Run: pip install feedparser")

    if log_callback:
        log_callback(f"Loading feed: {feed_url}\n")

    feed = feedparser.parse(feed_url)

    if feed.bozo and not feed.entries:
        raise ValueError(f"Invalid feed: {feed.bozo_exception}")

    episodes = []
    for entry in feed.entries:
        # Find audio enclosure
        audio_url = None
        for enclosure in entry.get('enclosures', []):
            if 'audio' in enclosure.get('type', ''):
                audio_url = enclosure.get('href') or enclosure.get('url')
                break

        # Also check media content
        if not audio_url:
            for media in entry.get('media_content', []):
                if 'audio' in media.get('type', ''):
                    audio_url = media.get('url')
                    break

        if audio_url:
            episodes.append({
                'title': entry.get('title', 'Untitled'),
                'published': entry.get('published', ''),
                'audio_url': audio_url,
                'duration': entry.get('itunes_duration', '')
            })

    if log_callback:
        log_callback(f"Found {len(episodes)} episodes with audio.\n")

    return episodes

def run_rss_load(feed_url, episode_tree, status_label, log_box, btn):
    """Load RSS feed and populate episode list."""
    try:
        status_label.config(text="Loading feed...")
        log_box.delete("1.0", tk.END)

        def log_callback(msg):
            log_box.insert(tk.END, msg)
            log_box.see(tk.END)

        episodes = parse_rss_feed(feed_url, log_callback)

        # Clear existing items
        for item in episode_tree.get_children():
            episode_tree.delete(item)

        # Store episodes data on tree widget
        episode_tree.episodes = episodes

        # Populate tree
        for i, ep in enumerate(episodes):
            episode_tree.insert('', 'end', iid=str(i), values=(
                ep['title'][:60] + ('...' if len(ep['title']) > 60 else ''),
                ep['published'][:20] if ep['published'] else '',
                ep['duration'] or ''
            ))

        status_label.config(text=f"Loaded {len(episodes)} episodes")

    except ImportError as e:
        status_label.config(text="Error: feedparser not installed")
        messagebox.showerror("Missing feedparser", str(e))
    except Exception as e:
        status_label.config(text="Failed to load feed.")
        messagebox.showerror("Error", f"Could not load feed: {e}")
    finally:
        btn.config(state=tk.NORMAL)

def on_rss_load_click(entry, episode_tree, status_label, log_box, btn):
    """Handle RSS load button click."""
    feed_url = entry.get().strip()
    if not feed_url:
        messagebox.showwarning("Missing URL", "Enter a podcast RSS feed URL.")
        return
    btn.config(state=tk.DISABLED)
    threading.Thread(
        target=run_rss_load,
        args=(feed_url, episode_tree, status_label, log_box, btn),
        daemon=True
    ).start()

def run_rss_transcribe(episodes, selected_indices, model_name, status_label, log_box, btn, root):
    """Download and transcribe selected episodes."""
    temp_path = None
    try:
        total = len(selected_indices)

        def log_callback(msg):
            # Thread-safe GUI update
            try:
                root.after(0, lambda: log_box.insert(tk.END, msg))
                root.after(0, lambda: log_box.see(tk.END))
            except:
                pass

        for i, idx in enumerate(selected_indices):
            ep = episodes[int(idx)]
            status_label.config(text=f"Processing {i+1}/{total}: {ep['title'][:30]}...")

            log_callback(f"\n--- Episode {i+1}/{total}: {ep['title']} ---\n")

            # Download
            temp_path = download_audio_url(ep['audio_url'], log_callback)

            # Transcribe
            text = transcribe_audio(temp_path, model_name, log_callback)

            # Save with episode title
            save_transcript(text, ep['title'], log_callback)

            # Cleanup
            if temp_path and os.path.exists(temp_path):
                os.remove(temp_path)
                temp_path = None

        status_label.config(text=f"Completed {total} episode(s)!")
        messagebox.showinfo("Done", f"Transcribed {total} episode(s) to your Claude folder.")

    except ImportError as e:
        status_label.config(text="Error: Missing dependency")
        messagebox.showerror("Missing Module", str(e))
    except Exception as e:
        status_label.config(text="Failed.")
        messagebox.showerror("Error", f"Failed: {e}")
    finally:
        if temp_path and os.path.exists(temp_path):
            try:
                os.remove(temp_path)
            except:
                pass
        btn.config(state=tk.NORMAL)

def on_rss_transcribe_click(episode_tree, model_var, status_label, log_box, btn, root):
    """Handle RSS transcribe button click."""
    selected = episode_tree.selection()
    if not selected:
        messagebox.showwarning("No Selection", "Select at least one episode to transcribe.")
        return

    episodes = getattr(episode_tree, 'episodes', [])
    if not episodes:
        messagebox.showwarning("No Episodes", "Load a feed first.")
        return

    btn.config(state=tk.DISABLED)
    threading.Thread(
        target=run_rss_transcribe,
        args=(episodes, selected, model_var.get(), status_label, log_box, btn, root),
        daemon=True
    ).start()

# ============================================
# Main GUI Setup
# ============================================
def create_gui():
    root = tk.Tk()
    root.title("Universal Transcript Tool")
    root.geometry("900x600")

    # Main container
    main_frame = ttk.Frame(root, padding=10)
    main_frame.pack(fill=tk.BOTH, expand=True)

    # Create notebook (tabs)
    notebook = ttk.Notebook(main_frame)
    notebook.pack(fill=tk.BOTH, expand=True, pady=(0, 10))

    # Shared log box at bottom
    log_frame = ttk.LabelFrame(main_frame, text="Log", padding=5)
    log_frame.pack(fill=tk.BOTH, expand=True)

    log_box = tk.Text(log_frame, height=12)
    log_scrollbar = ttk.Scrollbar(log_frame, orient="vertical", command=log_box.yview)
    log_box.configure(yscrollcommand=log_scrollbar.set)
    log_scrollbar.pack(side=tk.RIGHT, fill=tk.Y)
    log_box.pack(fill=tk.BOTH, expand=True)

    # ============================================
    # Tab 0: Smart Paste (Main Tab)
    # ============================================
    smart_frame = ttk.Frame(notebook, padding=15)
    notebook.add(smart_frame, text="Smart Paste")

    ttk.Label(smart_frame, text="Paste any URL:", font=('TkDefaultFont', 10, 'bold')).pack(anchor="w")
    smart_entry = ttk.Entry(smart_frame, width=80)
    smart_entry.pack(fill=tk.X, pady=5)

    # Options row
    options_row = ttk.Frame(smart_frame)
    options_row.pack(fill=tk.X, pady=10)

    ttk.Label(options_row, text="Whisper Model:").pack(side=tk.LEFT)
    smart_model_var = tk.StringVar(value=DEFAULT_MODEL)
    smart_model_combo = ttk.Combobox(options_row, textvariable=smart_model_var,
                                      values=WHISPER_MODELS, state="readonly", width=10)
    smart_model_combo.pack(side=tk.LEFT, padx=5)

    smart_transcribe_var = tk.BooleanVar(value=True)
    ttk.Checkbutton(options_row, text="Transcribe if no captions available",
                    variable=smart_transcribe_var).pack(side=tk.LEFT, padx=(20, 0))

    smart_status = ttk.Label(smart_frame, text="Ready")
    smart_status.pack(anchor="w", pady=5)

    smart_btn = ttk.Button(smart_frame, text="Process URL",
                           command=lambda: on_smart_paste_click(
                               smart_entry, smart_model_var, smart_transcribe_var,
                               smart_status, log_box, smart_btn))
    smart_btn.pack(anchor="w")

    # Supported sources info
    info_text = """Supported sources:
    - YouTube (uses captions if available, otherwise transcribes audio)
    - Apple Podcasts (extracts RSS feed)
    - Direct audio URLs (.mp3, .wav, .m4a, etc.)
    - RSS feeds (redirects to Podcast RSS tab)
    - 1000+ other sites via yt-dlp (Vimeo, SoundCloud, etc.)"""
    ttk.Label(smart_frame, text=info_text, foreground="gray", justify="left").pack(anchor="w", pady=(15, 0))

    # ============================================
    # Tab 1: YouTube
    # ============================================
    yt_frame = ttk.Frame(notebook, padding=15)
    notebook.add(yt_frame, text="YouTube")

    ttk.Label(yt_frame, text="Paste YouTube URL:").pack(anchor="w")
    yt_entry = ttk.Entry(yt_frame, width=80)
    yt_entry.pack(fill=tk.X, pady=5)

    yt_status = ttk.Label(yt_frame, text="Ready")
    yt_status.pack(anchor="w", pady=5)

    yt_btn = ttk.Button(yt_frame, text="Download Transcript",
                        command=lambda: on_youtube_click(yt_entry, yt_status, log_box, yt_btn))
    yt_btn.pack(anchor="w")

    ttk.Label(yt_frame, text="Uses yt-dlp to extract auto-generated captions (VTT format)",
              foreground="gray").pack(anchor="w", pady=(15, 0))

    # ============================================
    # Tab 2: Upload Audio
    # ============================================
    upload_frame = ttk.Frame(notebook, padding=15)
    notebook.add(upload_frame, text="Upload Audio")

    ttk.Label(upload_frame, text="Select audio file to transcribe:").pack(anchor="w")

    file_row = ttk.Frame(upload_frame)
    file_row.pack(fill=tk.X, pady=5)

    upload_file_label = ttk.Label(file_row, text="No file selected", width=60, relief="sunken")
    upload_file_label.pack(side=tk.LEFT, fill=tk.X, expand=True)

    browse_btn = ttk.Button(file_row, text="Browse...",
                            command=lambda: on_browse_click(upload_file_label))
    browse_btn.pack(side=tk.LEFT, padx=(10, 0))

    # Model selection
    model_row = ttk.Frame(upload_frame)
    model_row.pack(anchor="w", pady=10)

    ttk.Label(model_row, text="Whisper Model:").pack(side=tk.LEFT)
    upload_model_var = tk.StringVar(value=DEFAULT_MODEL)
    upload_model_combo = ttk.Combobox(model_row, textvariable=upload_model_var,
                                       values=WHISPER_MODELS, state="readonly", width=10)
    upload_model_combo.pack(side=tk.LEFT, padx=5)

    upload_status = ttk.Label(upload_frame, text="Ready")
    upload_status.pack(anchor="w", pady=5)

    upload_btn = ttk.Button(upload_frame, text="Transcribe",
                            command=lambda: on_upload_transcribe_click(
                                upload_file_label, upload_model_var, upload_status, log_box, upload_btn))
    upload_btn.pack(anchor="w")

    ttk.Label(upload_frame, text="Supports: MP3, WAV, M4A, FLAC, OGG, WMA, AAC",
              foreground="gray").pack(anchor="w", pady=(15, 0))

    # ============================================
    # Tab 3: Audio URL
    # ============================================
    url_frame = ttk.Frame(notebook, padding=15)
    notebook.add(url_frame, text="Audio URL")

    ttk.Label(url_frame, text="Enter direct URL to audio file:").pack(anchor="w")
    url_entry = ttk.Entry(url_frame, width=80)
    url_entry.pack(fill=tk.X, pady=5)

    # Model selection
    url_model_row = ttk.Frame(url_frame)
    url_model_row.pack(anchor="w", pady=10)

    ttk.Label(url_model_row, text="Whisper Model:").pack(side=tk.LEFT)
    url_model_var = tk.StringVar(value=DEFAULT_MODEL)
    url_model_combo = ttk.Combobox(url_model_row, textvariable=url_model_var,
                                    values=WHISPER_MODELS, state="readonly", width=10)
    url_model_combo.pack(side=tk.LEFT, padx=5)

    url_status = ttk.Label(url_frame, text="Ready")
    url_status.pack(anchor="w", pady=5)

    url_btn = ttk.Button(url_frame, text="Download & Transcribe",
                         command=lambda: on_url_transcribe_click(
                             url_entry, url_model_var, url_status, log_box, url_btn))
    url_btn.pack(anchor="w")

    ttk.Label(url_frame, text="Downloads audio file and transcribes using Whisper",
              foreground="gray").pack(anchor="w", pady=(15, 0))

    # ============================================
    # Tab 4: Podcast RSS
    # ============================================
    rss_frame = ttk.Frame(notebook, padding=15)
    notebook.add(rss_frame, text="Podcast RSS")

    ttk.Label(rss_frame, text="Enter podcast RSS feed URL:").pack(anchor="w")

    rss_url_row = ttk.Frame(rss_frame)
    rss_url_row.pack(fill=tk.X, pady=5)

    rss_entry = ttk.Entry(rss_url_row, width=70)
    rss_entry.pack(side=tk.LEFT, fill=tk.X, expand=True)

    rss_load_btn = ttk.Button(rss_url_row, text="Load Feed")
    rss_load_btn.pack(side=tk.LEFT, padx=(10, 0))

    # Episode list
    ttk.Label(rss_frame, text="Episodes (select to transcribe):").pack(anchor="w", pady=(10, 5))

    tree_frame = ttk.Frame(rss_frame)
    tree_frame.pack(fill=tk.BOTH, expand=True)

    episode_tree = ttk.Treeview(tree_frame, columns=("title", "date", "duration"),
                                 show="headings", selectmode="extended", height=6)
    episode_tree.heading("title", text="Title")
    episode_tree.heading("date", text="Published")
    episode_tree.heading("duration", text="Duration")
    episode_tree.column("title", width=350)
    episode_tree.column("date", width=150)
    episode_tree.column("duration", width=80)

    tree_scroll = ttk.Scrollbar(tree_frame, orient="vertical", command=episode_tree.yview)
    episode_tree.configure(yscrollcommand=tree_scroll.set)
    tree_scroll.pack(side=tk.RIGHT, fill=tk.Y)
    episode_tree.pack(fill=tk.BOTH, expand=True)

    # Configure load button command after episode_tree exists
    rss_load_btn.config(command=lambda: on_rss_load_click(
        rss_entry, episode_tree, rss_status, log_box, rss_load_btn))

    # Model selection and transcribe button
    rss_bottom_row = ttk.Frame(rss_frame)
    rss_bottom_row.pack(fill=tk.X, pady=10)

    ttk.Label(rss_bottom_row, text="Whisper Model:").pack(side=tk.LEFT)
    rss_model_var = tk.StringVar(value=DEFAULT_MODEL)
    rss_model_combo = ttk.Combobox(rss_bottom_row, textvariable=rss_model_var,
                                    values=WHISPER_MODELS, state="readonly", width=10)
    rss_model_combo.pack(side=tk.LEFT, padx=5)

    rss_transcribe_btn = ttk.Button(rss_bottom_row, text="Transcribe Selected",
                                     command=lambda: on_rss_transcribe_click(
                                         episode_tree, rss_model_var, rss_status, log_box, rss_transcribe_btn, root))
    rss_transcribe_btn.pack(side=tk.LEFT, padx=(20, 0))

    rss_status = ttk.Label(rss_frame, text="Ready")
    rss_status.pack(anchor="w")

    return root

if __name__ == "__main__":
    root = create_gui()
    root.mainloop()
