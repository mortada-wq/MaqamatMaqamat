import yt_dlp
import os

channel_url = "https://www.youtube.com/c/iraqimaqam/playlists"
output_dir = "downloads_mp3"

os.makedirs(output_dir, exist_ok=True)

ydl_opts_playlists = {
    "extract_flat": True,
}

print("Fetching playlists...")
with yt_dlp.YoutubeDL(ydl_opts_playlists) as ydl:
    result = ydl.extract_info(channel_url, download=False)
    playlists = result.get("entries", [])

print(f"Found {len(playlists)} playlists.")

for idx, pl in enumerate(playlists):
    pl_url = pl.get("url")
    pl_title = pl.get("title", f"playlist_{idx}")
    # sanitize title
    pl_title_safe = "".join(c for c in pl_title if c.isalnum() or c in (' ', '_', '-')).strip()
    print(f"\n[{idx+1}/{len(playlists)}] Downloading playlist: {pl_title} ({pl_url})")

    pl_dir = os.path.join(output_dir, pl_title_safe)
    os.makedirs(pl_dir, exist_ok=True)

    ydl_opts_audio = {
        "format": "bestaudio/best",
        "postprocessors": [{
            "key": "FFmpegExtractAudio",
            "preferredcodec": "mp3",
            "preferredquality": "192",
        }],
        "outtmpl": os.path.join(pl_dir, "%(title)s.%(ext)s"),
        "ignoreerrors": True,
        "nooverwrites": True,
    }

    try:
        with yt_dlp.YoutubeDL(ydl_opts_audio) as ydl_audio:
            ydl_audio.download([pl_url])
    except Exception as e:
        print(f"Error downloading playlist {pl_title}: {e}")

print("\nAll downloads and conversions completed.")
