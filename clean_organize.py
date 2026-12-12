import os
import shutil
import unicodedata

final_dir = "Iraqi_Maqam_MP3_Clean"
if os.path.exists(final_dir):
    shutil.rmtree(final_dir)
os.makedirs(final_dir, exist_ok=True)

raw_dir = "downloads_raw"

def slugify(text):
    text = unicodedata.normalize('NFKD', text).encode('ascii', 'ignore').decode('ascii')
    text = "".join(c if c.isalnum() or c in (' ', '_', '-') else '_' for c in text)
    return " ".join(text.split()).strip()

seen_sizes = set()
counter = 1

for root, dirs, files in os.walk(raw_dir):
    for f in sorted(files):
        if f.endswith(".mp3"):
            src_path = os.path.join(root, f)
            if not os.path.exists(src_path):
                continue
            size = os.path.getsize(src_path)
            if size in seen_sizes:
                continue
            seen_sizes.add(size)

            base_name = os.path.splitext(f)[0]
            eng = slugify(base_name)
            if not eng or len(eng) < 2:
                eng = f"maqam_track_{counter}"

            new_name = f"{counter:03d}_{eng}.mp3"
            dest_path = os.path.join(final_dir, new_name)

            with open(src_path, 'rb') as fsrc, open(dest_path, 'wb') as fdst:
                shutil.copyfileobj(fsrc, fdst)
            counter += 1

print(f"Cleaned and organized {counter - 1} unique MP3 files into '{final_dir}/'")
