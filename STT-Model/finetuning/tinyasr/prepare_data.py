"""Turn the clips cached by qwen3_asr_lora.ipynb (data/qwen3-asr/) into TinyASR training cuts, labelled ar_dz.

The same clips as the Qwen run, so the two fine-tunes can be compared. The cleanup only removes what the Arabic
tokenizer cannot write (invisible direction marks, markdown ` _ *, presentation-form letters via NFKC); clips that
still have unknown characters (stray Cyrillic, Hebrew or Devanagari in the AI-made transcripts) are dropped.
Every split but "valid" also gets NAME.mix.json, the training mix file the trainer reads.
Run by train.sh, which sets the V5_* variables the tokenizer reads.
usage: prepare_data.py DATA_DIR TOK_DIR OUT_DIR LANG SPLIT:NAME [SPLIT:NAME ...]
"""
import json, re, subprocess, sys, unicodedata
from pathlib import Path
import soundfile as sf
from v5tok import Tokenizer

MAX_CHARS_PER_SEC = 40   # as in qwen3_asr_lora.ipynb: more is a looping transcript
MIN_SEC, MAX_SEC = 0.5, 30.0   # prepare_cuts.py refuses clips outside this range


def clean(text):
    text = unicodedata.normalize("NFKC", text)
    text = "".join(" " if unicodedata.category(c) == "Cf" or c in "`_*" else c for c in text)
    return re.sub(r"\s+", " ", text).strip()


def main(data_dir, tok_dir, out_dir, lang, *splits):
    data_dir, out_dir = Path(data_dir).resolve(), Path(out_dir).resolve()
    tok = Tokenizer(tok_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    for spec in splits:
        split, name = spec.split(":")
        cuts = out_dir / f"{name}.jsonl.gz"
        if cuts.exists():
            print(f"{cuts.name}: exists, kept")
            continue
        rows, dropped = [], {"looping": 0, "duration": 0, "empty": 0, "unknown chars": 0}
        for line in open(data_dir / f"{split}.jsonl", encoding="utf-8"):
            r = json.loads(line)
            audio = data_dir / split / Path(r["audio"]).name   # rebuilt, as in the notebooks
            sec, text = sf.info(audio).duration, clean(r["ref"])
            reason = ("looping" if len(r["ref"]) > MAX_CHARS_PER_SEC * sec else
                      "duration" if not MIN_SEC <= sec <= MAX_SEC else
                      "empty" if not text else
                      "unknown chars" if 2 in tok.encode(text, lang) else None)   # id 2 = <unk>
            if reason:
                dropped[reason] += 1
            else:
                rows.append({"audio": str(audio), "text": text, "id": f"{name}-{audio.stem}"})
        manifest = out_dir / f"{name}.jsonl"
        manifest.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows), encoding="utf-8")
        print(f"{split} -> {name}: {len(rows)} clips kept, dropped {dropped}")
        mix = ["--out-mix", str(out_dir / f"{name}.mix.json")] if name != "valid" else []
        subprocess.run([sys.executable, str(Path(__file__).parent / "build/hf/train/prepare_cuts.py"),
                        "--input", str(manifest), "--lang", lang, "--out-cuts", str(cuts), *mix], check=True)


if __name__ == "__main__":
    main(*sys.argv[1:])
