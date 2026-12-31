"""Export the Casablanca (Algeria) validation clips that val-200 does not use, as data/qwen3-asr/valrest-all/.

val-200 is the first 200 clips qwen3_asr_lora.ipynb kept from the validation split, in order; this replays that
selection with the same filters, checks it gives val-200's transcripts, and writes every later kept clip in the
same format (WAV + JSONL with "ref"). The test split is not touched; a clip that is also in it (same transcript
and length: Casablanca has one such duplicate) is skipped.
Needs the main environment (datasets, librosa). From STT-Model/:  uv run python finetuning/tinyasr/fetch_casablanca.py
"""
import io, json, re
from pathlib import Path
import librosa, soundfile as sf
from datasets import load_dataset, Audio

DATA_DIR = Path(__file__).resolve().parents[1] / "data" / "qwen3-asr"
SR, MIN_SEC, MAX_SEC, MAX_CHARS_PER_SEC = 16000, 0.5, 30.0, 40   # as in qwen3_asr_lora.ipynb
TAG_RE = re.compile(r"<[^>]*>|\[[^\]]*\]")
DIACRITICS = re.compile(r"[\u064B-\u0652\u0670\u0640]")


def clean_target(text):   # as in qwen3_asr_lora.ipynb
    text = DIACRITICS.sub("", TAG_RE.sub(" ", text or ""))
    return re.sub(r"\s+", " ", text).strip()


def decode(audio_field):   # as in qwen3_asr_lora.ipynb
    data, sr = sf.read(io.BytesIO(audio_field["bytes"]), dtype="float32", always_2d=True)
    data = data.mean(axis=1)
    return librosa.resample(data, orig_sr=sr, target_sr=SR) if sr != SR else data


def main():
    val200 = [json.loads(line)["ref"] for line in open(DATA_DIR / "val-200.jsonl", encoding="utf-8")]
    test = {(r["ref"], sf.info(DATA_DIR / "test-all" / Path(r["audio"]).name).frames)
            for r in map(json.loads, open(DATA_DIR / "test-all.jsonl", encoding="utf-8"))}
    manifest, folder = DATA_DIR / "valrest-all.jsonl", DATA_DIR / "valrest-all"
    if manifest.exists():
        print(manifest, "exists, kept"); return
    folder.mkdir(exist_ok=True)
    ds = load_dataset("UBC-NLP/Casablanca", "Algeria", split="validation", streaming=True)
    kept, out, in_test = 0, [], 0
    for ex in ds.cast_column("audio", Audio(decode=False)):
        text = clean_target(ex["transcription"])
        if not text:
            continue
        wav = decode(ex["audio"])
        sec = len(wav) / SR
        if not MIN_SEC <= sec <= MAX_SEC or len(text) > MAX_CHARS_PER_SEC * sec:
            continue
        if kept < len(val200):   # still inside val-200: must be the same clip, in the same order
            assert text == val200[kept], f"clip {kept} differs from val-200: {text!r} vs {val200[kept]!r}"
            kept += 1
            continue
        if (text, len(wav)) in test:
            in_test += 1
            continue
        path = folder / f"{len(out):06d}.wav"
        sf.write(path, wav, SR)
        out.append({"audio": str(path), "ref": text})
    assert kept == len(val200), f"only {kept} of val-200's clips found"
    with open(manifest, "w", encoding="utf-8") as f:   # written last: it marks the export as finished
        f.writelines(json.dumps(r, ensure_ascii=False) + "\n" for r in out)
    print(f"{manifest.name}: {len(out)} clips, {sum(sf.info(r['audio']).duration for r in out) / 60:.1f} min "
          f"(after the {kept} val-200 clips, all matched; {in_test} also in test, skipped)")


if __name__ == "__main__":
    main()
