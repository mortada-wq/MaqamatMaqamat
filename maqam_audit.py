#!/usr/bin/env python3
"""
maqam_audit.py — read a folder of audio + maqam JSON sidecars, print the real
inventory, and emit a dataset.json that ACE-Step 1.5 can actually consume.

    python maqam_audit.py inspect "/Users/mortadagzar/Documents/allsahib/maqamat/maqams"
    python maqam_audit.py build   "/Users/..." --out dataset.json --dry-run
    python maqam_audit.py build   "/Users/..." --out dataset.json

Why this exists
  * ACE-Step's scanner only reads caption / bpm / keyscale / timesignature /
    language. Rich fields (maqam_family, iqa, region, mood) must be flattened
    into the caption or they never reach the model.
  * keyscale is a closed set of 70 Western keys, so it is left EMPTY here on
    purpose. The maqam lives at the front of the caption.
  * durations are recomputed from the audio, not trusted from JSON.
No hard dependencies (soundfile / mutagen / wave are tried in order).
"""
import argparse, json, sys, statistics
from collections import Counter, defaultdict
from pathlib import Path

AUDIO_EXT = {".wav", ".mp3", ".flac", ".ogg", ".opus", ".m4a", ".aiff"}
TRAIN_MAX = 240          # trainer crop
TRAIN_MIN = 30           # below this, too little context
CAPTION_WORDS = 45       # prompt is truncated at 256 tokens incl. template

# only iqa'at we are confident are 4/4; anything else stays blank (= N/A)
TIMESIG = {"wahda": "4", "wahda w nuss": "4", "chobi": "4", "hacha": "4",
           "darij": "4", "baladi": "4", "maqsum": "4", "ayyub": "2"}


def norm(s):
    return str(s).strip().lower().replace("_", " ").replace("-", " ").strip()


def pick(rec, *names):
    low = {norm(k).replace(" ", "_"): v for k, v in rec.items()}
    for n in names:
        v = low.get(n)
        if v not in (None, "", [], {}):
            return v
    return ""


def duration(p):
    try:
        import soundfile as sf
        i = sf.info(str(p))
        return i.frames / i.samplerate
    except Exception:
        pass
    try:
        import wave
        with wave.open(str(p)) as w:
            return w.getnframes() / w.getframerate()
    except Exception:
        pass
    try:
        from mutagen import File as MF
        f = MF(str(p))
        if f and getattr(f, "info", None):
            return float(f.info.length)
    except Exception:
        pass
    return 0.0


def scan(root):
    audio, jsons, empty, tmp = {}, {}, [], []
    for p in root.rglob("*"):
        if not p.is_file():
            continue
        name = p.name
        if name.startswith("."):
            continue
        if name.startswith("__tmp__"):
            tmp.append(p)
            continue
        if p.suffix.lower() == ".json":
            if p.stat().st_size == 0:
                empty.append(p)
            else:
                jsons[p.stem] = p
        elif p.suffix.lower() in AUDIO_EXT:
            audio[p.stem] = p
    return audio, jsons, empty, tmp


def load(p):
    try:
        raw = p.read_text(encoding="utf-8").strip()
        return json.loads(raw) if raw else None
    except Exception:
        return None


def compose(rec, instrumental):
    parts = []
    maqam = pick(rec, "maqam", "maqam_name", "mode")
    if maqam:
        parts.append("maqam " + norm(maqam))
    iqa = pick(rec, "iqa", "iqa_rhythm", "rhythm", "meter")
    if iqa:
        parts.append("iqa " + norm(iqa))
    ins = pick(rec, "instruments", "instrumentation", "instrument", "lead_instrument")
    if isinstance(ins, list):
        ins = ", ".join(str(x) for x in ins)
    if ins:
        parts.append(str(ins))
    if instrumental:
        parts.append("instrumental")
    for key in ("region", "regional_style", "mood", "tempo_feel"):
        v = pick(rec, key)
        if isinstance(v, list):
            v = ", ".join(str(x) for x in v)
        if v:
            parts.append(norm(v))
    words = ", ".join(parts).split()
    return " ".join(words[:CAPTION_WORDS])


def cmd_inspect(a):
    root = Path(a.path)
    audio, jsons, empty, tmp = scan(root)
    print(f"=== FILES ===\n  audio {len(audio)} · json {len(jsons)} · "
          f"empty json {len(empty)} · __tmp__ {len(tmp)}")
    orphan_audio = sorted(set(audio) - set(jsons))
    orphan_json = sorted(set(jsons) - set(audio))
    if orphan_audio:
        print(f"  audio without json: {len(orphan_audio)}  e.g. {orphan_audio[:5]}")
    if orphan_json:
        print(f"  json without audio: {len(orphan_json)}  e.g. {orphan_json[:5]}")

    recs = {}
    for stem, p in jsons.items():
        r = load(p)
        if isinstance(r, dict):
            recs[stem] = r
    if not recs:
        sys.exit("no readable JSON records found")

    keys = Counter()
    for r in recs.values():
        keys.update(r.keys())
    print(f"\n=== SCHEMA ({len(keys)} fields) ===")
    for k, c in keys.most_common():
        print(f"  {k:28s} {c}")

    sample = next(iter(recs.values()))
    print("\n--- sample record ---")
    print(json.dumps(sample, ensure_ascii=False, indent=2)[:900])

    groups = defaultdict(Counter)
    for r in recs.values():
        for label, names in (("maqam", ("maqam", "maqam_name", "mode")),
                             ("family", ("maqam_family", "family", "maqam_group")),
                             ("iqa", ("iqa", "iqa_rhythm", "rhythm", "meter"))):
            v = pick(r, *names)
            if v:
                groups[label][norm(v)] += 1
    for label in ("maqam", "family", "iqa"):
        c = groups[label]
        if not c:
            continue
        print(f"\n=== {label.upper()} INVENTORY — {len(c)} distinct ===")
        width = max((len(k) for k in c), default=8)
        for k, n in c.most_common():
            bar = "#" * min(40, n)
            print(f"  {k:{width}s} {n:4d}  {bar}")
        # spelling variants: same letters, different tail
        stems = defaultdict(list)
        for k in c:
            stems[k[:4]].append(k)
        for base, variants in stems.items():
            if len(variants) > 1:
                print(f"  !! variants of one maqam: {', '.join(variants)} — pick one")

    durs = [duration(p) for p in audio.values()]
    durs = [d for d in durs if d > 0]
    if durs:
        total = sum(durs)
        print(f"\n=== DURATION ===\n  total {total/3600:.2f} h · min {min(durs):.0f}s · "
              f"median {statistics.median(durs):.0f}s · max {max(durs):.0f}s")
        print(f"  over {TRAIN_MAX}s: {sum(d > TRAIN_MAX for d in durs)}  "
              f"under {TRAIN_MIN}s: {sum(d < TRAIN_MIN for d in durs)}")

    lens = []
    for stem, r in recs.items():
        ins = "instrumental" in json.dumps(r, ensure_ascii=False).lower()
        cap = compose(r, ins)
        lens.append(len(cap.split()))
    if lens:
        print(f"\n=== CAPTIONS (generated) ===\n  median {statistics.median(lens):.0f} words · "
              f"max {max(lens)} (cap {CAPTION_WORDS})")
        print(f"  over budget: {sum(n > CAPTION_WORDS for n in lens)}")


def cmd_build(a):
    root = Path(a.path)
    audio, jsons, empty, tmp = scan(root)
    samples, warn = [], []

    for stem in sorted(set(audio) & set(jsons)):
        r = load(jsons[stem]) or {}
        blob = json.dumps(r, ensure_ascii=False).lower()
        instrumental = ("vocal" not in blob) or ("instrumental" in blob) or a.all_instrumental
        caption = compose(r, instrumental)
        if not caption:
            warn.append(f"{stem}: empty caption")
        dur = duration(audio[stem])
        iqa = norm(pick(r, "iqa", "iqa_rhythm", "rhythm", "meter"))
        bpm = pick(r, "bpm", "tempo_bpm")
        try:
            bpm = int(float(bpm)) if str(bpm).strip() else None
        except Exception:
            bpm = None

        samples.append({
            "audio_path": "./" + audio[stem].relative_to(root).as_posix(),
            "filename": audio[stem].name,
            "caption": caption,
            "genre": norm(pick(r, "maqam_family", "family")) or "iraqi maqam",
            "lyrics": "[Instrumental]" if instrumental else "",
            "raw_lyrics": "", "formatted_lyrics": "",
            "bpm": bpm,
            "keyscale": "",                    # maqams are not Western keys
            "timesignature": TIMESIG.get(iqa, ""),
            "duration": round(dur, 1),
            "language": "instrumental" if instrumental else "ar",
            "is_instrumental": instrumental,
            "custom_tag": a.tag,
            "labeled": bool(caption),
            "prompt_override": None,
        })
        if dur > TRAIN_MAX:
            warn.append(f"{stem}: {dur:.0f}s > {TRAIN_MAX}s (will be cropped — cut it yourself)")
        if dur < TRAIN_MIN:
            warn.append(f"{stem}: {dur:.0f}s < {TRAIN_MIN}s")
        if iqa and iqa not in TIMESIG:
            warn.append(f"{stem}: iqa '{iqa}' has no confident time signature — left blank")

    if a.dry_run:
        for s in samples[:6]:
            print(f"{s['filename']}\n  -> {s['caption']}\n  ts={s['timesignature'] or 'N/A'} "
                  f"bpm={s['bpm']} dur={s['duration']}")
        print(f"\n{len(samples)} samples, {len(warn)} warnings")
        return

    out = Path(a.out)
    out.write_text(json.dumps({
        "metadata": {
            "name": a.name, "custom_tag": a.tag, "tag_position": "prepend",
            "num_samples": len(samples),
            "all_instrumental": all(s["is_instrumental"] for s in samples),
            "genre_ratio": 0,
        },
        "samples": samples,
    }, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    print(f"wrote {out}  ({len(samples)} samples)")
    if warn:
        print(f"\n{len(warn)} warnings:")
        for w in warn[:30]:
            print("  -", w)
        if len(warn) > 30:
            print(f"  ... and {len(warn)-30} more")


def main():
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)

    i = sub.add_parser("inspect", help="print schema, maqam inventory, duration + caption stats")
    i.add_argument("path")
    i.set_defaults(fn=cmd_inspect)

    b = sub.add_parser("build", help="emit an ACE-Step dataset.json")
    b.add_argument("path")
    b.add_argument("--out", default="dataset.json")
    b.add_argument("--tag", default="iraqi maqam")
    b.add_argument("--name", default="iraqi_maqam")
    b.add_argument("--all-instrumental", action="store_true")
    b.add_argument("--dry-run", action="store_true")
    b.set_defaults(fn=cmd_build)

    a = ap.parse_args()
    a.fn(a)


if __name__ == "__main__":
    main()
