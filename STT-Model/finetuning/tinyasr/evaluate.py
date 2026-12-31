"""Score a TinyASR model file on the clips cached by qwen3_asr_lora.ipynb, normalized as in compare_models.ipynb.

usage: evaluate.py MODEL.tzf SPLIT [OUT.json]   e.g. evaluate.py build/ar.tzf test-all
"""
import json, re, sys, time, unicodedata
from pathlib import Path
import jiwer, soundfile as sf
from tinyasr import TinyASR

DATA_DIR = Path(__file__).resolve().parents[1] / "data" / "qwen3-asr"
TAG_RE = re.compile(r"<[^>]*>|\[[^\]]*\]")
DIACRITICS = re.compile(r"[\u064B-\u0652\u0670\u0640]")


def normalize(text):   # copied from compare_models.ipynb: keep the two in step
    text = unicodedata.normalize("NFKC", TAG_RE.sub(" ", text or "")).lower()
    text = DIACRITICS.sub("", text)
    text = re.sub("[إأآٱ]", "ا", text).replace("ى", "ي").replace("ة", "ه")
    text = re.sub(r"[^\w\s']", " ", text)
    return re.sub(r"\s+", " ", text).strip()


def main(model, split, out=None, lang="ar-DZ"):
    rows = [json.loads(line) for line in open(DATA_DIR / f"{split}.jsonl", encoding="utf-8")]
    asr, start = TinyASR(lang=lang, model=model), time.time()
    hyps = [asr.transcribe(sf.read(DATA_DIR / split / Path(r["audio"]).name, dtype="float32")[0]) for r in rows]
    asr.close()
    refs, hyp_n = [normalize(r["ref"]) for r in rows], [normalize(h) for h in hyps]
    res = {"model": str(model), "split": split, "lang": lang, "n_clips": len(rows),
           "wer": round(100 * jiwer.wer(refs, hyp_n), 2), "cer": round(100 * jiwer.cer(refs, hyp_n), 2)}
    print(f"{Path(model).name} {split} ({len(rows)} clips, {time.time() - start:.0f} s): WER {res['wer']} CER {res['cer']}")
    if out:
        Path(out).write_text(json.dumps({**res, "hyps": hyps}, ensure_ascii=False, indent=1), encoding="utf-8")
    return res


if __name__ == "__main__":
    main(*sys.argv[1:])
