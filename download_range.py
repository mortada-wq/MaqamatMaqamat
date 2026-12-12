import yt_dlp
import os
import shutil
import unicodedata

channel_url = "https://www.youtube.com/c/iraqimaqam/playlists"
raw_dir = "downloads_raw"
final_dir = "Iraqi_Maqam_MP3"

os.makedirs(raw_dir, exist_ok=True)
os.makedirs(final_dir, exist_ok=True)

print("Fetching playlists...")
ydl_opts_playlists = {"extract_flat": True}
with yt_dlp.YoutubeDL(ydl_opts_playlists) as ydl:
    result = ydl.extract_info(channel_url, download=False)
    playlists = result.get("entries", [])

print(f"Total playlists found: {len(playlists)}")

# Playlists from index 13 to 29 (items 14 to 30)
start_idx = 13
end_idx = min(29, len(playlists) - 1)

print(f"Processing playlists from index {start_idx+1} to {end_idx+1}")

seen_hashes = set()
# Determine starting global counter based on existing files in final_dir
existing_files = os.listdir(final_dir)
global_counter = len(existing_files) + 1

def slugify(text):
    text = unicodedata.normalize('NFKD', text).encode('ascii', 'ignore').decode('ascii')
    text = "".join(c if c.isalnum() or c in (' ', '_', '-') else '_' for c in text)
    return " ".join(text.split()).strip()

for idx in range(start_idx, end_idx + 1):
    pl = playlists[idx]
    pl_url = pl.get("url")
    pl_title = pl.get("title", f"playlist_{idx}")
    print(f"\n[{idx+1}/{len(playlists)}] Playlist: {pl_title} ({pl_url})")

    ydl_opts_audio = {
        "format": "bestaudio/best",
        "remote_components": ["ejs:github"],
        "postprocessors": [{
            "key": "FFmpegExtractAudio",
            "preferredcodec": "mp3",
            "preferredquality": "192",
        }],
        "outtmpl": os.path.join(raw_dir, "%(title)s.%(ext)s"),
        "ignoreerrors": True,
        "nooverwrites": True,
    }

    try:
        with yt_dlp.YoutubeDL(ydl_opts_audio) as ydl_audio:
            info = ydl_audio.extract_info(pl_url, download=True)
            if info and "entries" in info:
                for entry in info["entries"]:
                    if not entry:
                        continue
                    video_title = entry.get("title", "unknown")
                    safe_title = "".join(c for c in video_title if c.isalnum() or c in (' ', '_', '-')).strip()
                    
                    mp3_path = None
                    for root, dirs, filenames in os.walk(raw_dir):
                        for name in filenames:
                            if name.endswith(".mp3") and (video_title in name or safe_title in name or name.startswith(safe_title[:10])):
                                mp3_path = os.path.join(root, name)
                                break
                        if mp3_path:
                            break
                    
                    if mp3_path and os.path.exists(mp3_path):
                        file_size = os.path.getsize(mp3_path)
                        if file_size in seen_hashes:
                            print(f"Skipping duplicate: {video_title}")
                            continue
                        seen_hashes.add(file_size)

                        eng_name = slugify(video_title)
                        if not eng_name:
                            eng_name = f"track_{global_counter}"
                        
                        new_filename = f"{global_counter:03d}_{eng_name}.mp3"
                        dest_path = os.path.join(final_dir, new_filename)
                        
                        # Remove bad empty named files if any
                        bad_empty = os.path.join(final_dir, f"{global_counter:03d}__.mp3")
                        if os.path.exists(bad_empty):
                            os.remove(bad_empty)

                        if not os.path.exists(dest_path):
                            shutil.copy2(mp3_path, dest_path)
                            print(f"Copied & Renamed: {new_filename}")
                            global_counter += 1
    except Exception as e:
        print(f"Error processing playlist {pl_title}: {e}")

print(f"\nDone! All unique tracks from playlists 14 to 30 are organized in '{final_dir}/'. Total unique tracks: {global_counter - 1}")
