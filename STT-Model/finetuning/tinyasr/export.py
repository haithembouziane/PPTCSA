"""Average training checkpoints and export them as a TinyASR model file (.tzf), INT4 like the shipped Arabic pack.

usage: export.py OUT.tzf CHECKPOINT [CHECKPOINT ...]   (run by train.sh, which sets the V5_* variables)
Averaging the last checkpoints of the learning-rate cooldown is what TinyASR's train/README.md recommends.
Without QAT the INT4 rounding is applied once here (post-training quantization).
"""
import os, subprocess, sys
from pathlib import Path
import torch

TRAIN = Path(__file__).resolve().parent / "build/hf/train"
# what ar.tzf.gz uses (checked with model_io.read_tzf); TZF_SCHEME=all=8 gives an 8-bit file (larger, near float)
SCHEME = os.environ.get("TZF_SCHEME", "all=4g64,join=8,dec=8,embed=8")


def main(out, *ckpts):
    avg, last = None, None
    for f in ckpts:
        last = torch.load(f, map_location="cpu", weights_only=False)
        if avg is None:
            avg = {k: v.double() if v.is_floating_point() else v for k, v in last["model"].items()}
        else:
            for k, v in last["model"].items():
                if v.is_floating_point():
                    avg[k] += v.double()
    avg = {k: (v / len(ckpts)).float() if v.is_floating_point() else v for k, v in avg.items()}
    merged = Path(out).with_suffix(".pt")
    # the exporter reads the architecture (encoder_dim, ...) from the checkpoint's saved params
    torch.save({**{k: v for k, v in last.items() if k not in ("model", "model_avg", "optimizer", "scheduler",
                                                              "grad_scaler", "sampler")}, "model": avg}, merged)
    subprocess.run([sys.executable, str(TRAIN / "support/export_tzf2.py"), str(merged),
                    str(TRAIN.parent / "checkpoints/float32/ar/tokenizer"), str(out), SCHEME], check=True)
    merged.unlink()
    print(f"{out}: average of {len(ckpts)} checkpoints: {', '.join(Path(f).stem for f in ckpts)}")


if __name__ == "__main__":
    main(*sys.argv[1:])
