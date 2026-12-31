# Fine-tuning approach

Experiments that fine-tune open STT models (Qwen3-ASR, Whisper)
on our own data, to compare against the API approach in `../api/`.

| Folder       | What goes in it                                        |
|--------------|--------------------------------------------------------|
| `configs/`   | Training settings per experiment (model, data, hyperparameters) |
| `scripts/`   | Data preparation, training and evaluation scripts      |
| `notebooks/` | Exploration and result analysis                        |
| `data/`      | Datasets (not in git)                                  |
| `outputs/`   | Checkpoints, logs and metrics (not in git)             |
| `tinyasr/`   | Separate TinyASR pipeline (Telegram's CPU model, Algerian tag `ar-DZ`) |

## TinyASR

A second model family, kept apart from the Qwen pipeline: it is a Rust library, not a Hugging Face model.
`tinyasr/setup.sh` builds it and downloads its Arabic model into `tinyasr/build/` (needs git, Rust with `cargo`,
a C compiler and curl); after that `compare_models.ipynb` scores it with the other systems. It runs on the CPU.

**Fine-tuning** has its own environment (`tinyasr/pyproject.toml`: k2 and icefall need an exact torch + CUDA
build, 2.15.0 + CUDA 13.2 here). From `tinyasr/`: `uv sync`, then `bash train.sh`. It downloads TinyASR's training
code and the Arabic float32 checkpoint, applies `trainer.patch`, turns the Qwen notebook's cached clips into
training data labelled `ar_dz` (`prepare_data.py`), trains, averages the last checkpoints, exports an INT4 `.tzf`
(`export.py`) and scores it (`evaluate.py`). About 7 minutes per pass over the 18 h on an 8 GB GPU.

| TinyASR `ar-DZ` (same clips and normalization as `compare_models`) | Validation WER / CER | Test WER / CER |
|---|---|---|
| As shipped | 47.99 / 15.95 | 50.90 / 16.93 |
| Fine-tuned on Kahwa, `LR_SCALE=0.02 STEPS=300` | 46.94 / 15.61 | 51.81 / 17.59 |
| Fine-tuned on Kahwa, `LR_SCALE=0.1 STEPS=1000` | 53.84 / 18.97 | 54.55 / 19.19 |
| Fine-tuned on 630 unused Casablanca validation clips, `TRAIN=valrest-all LR_SCALE=0.02 STEPS=300` | 46.00 / 15.19 | **46.97 / 16.27** |
| The same at `LR_SCALE=0.05` | 44.80 / 15.85 | 47.23 / 17.44 |

Fine-tuning on Kahwa does not help on Casablanca: gently it changes little, longer it gets worse. The model
already knows Algerian Darija, and Kahwa is one speaker with its own spelling (لي for اللي, French often in Latin
letters), which the model copies while forgetting words it knew.

In-domain clips do help: 45 minutes of Casablanca speech take test WER down about 4 points (CER less: much of
the gain is Casablanca's spelling). `fetch_casablanca.py` (main environment) exports them as `valrest-all`:
the validation clips after the 200 in `val-200`, checked clip by clip, without the one clip Casablanca also has
in its test split. Casablanca is CC BY-NC-ND, so a model trained on it is for evaluation, not for sharing.

`trainer.patch` fixes what the published trainer gets wrong for this pack: it adds the trained per-dialect decoder
vector (`lang_dec`), which the `zipformer_v9a` recipe would drop, allows a single training set in `mix.json`, makes
the validation interval settable, and adds a missing `import os` to the exporter.

## Setup (local)

The packages are in `../pyproject.toml`. From `STT-Model/`:

    uv sync

Then open a notebook with `STT-Model/.venv` as the Jupyter kernel.

`qwen-asr` pins `transformers==4.57.6` and `accelerate==1.12.0`, so the project stays on those versions
(and on `huggingface-hub` below 1.0) until `qwen-asr` is updated.

## Running on an HPC

`run_hpc.sh` installs the environment and runs `qwen3_asr_lora.ipynb`, then `compare_models.ipynb`,
without a browser. From `STT-Model/`:

    sbatch finetuning/run_hpc.sh      # SLURM; or `bash finetuning/run_hpc.sh` on a GPU node

Requirements:
- **One NVIDIA GPU.** The batch size adapts to its memory (8 clips on 40 GB, 16 on 80 GB; 1.7B needs twice the memory). More GPUs are not used.
- **NVIDIA driver 580 or newer.** `uv.lock` installs PyTorch 2.15 built for CUDA 13.2. `nvidia-smi` shows the
  driver version; with an older driver PyTorch will not see the GPU.
- **`uv`** (https://docs.astral.sh/uv/). It installs Python 3.14 and the exact package versions in `uv.lock`.
- **About 15 GB of disk:** 2.2 GB of prepared audio, about 5 GB of model weights (in `data/hf-cache/`),
  and about 4 GB of results.
- Add the cluster's partition or account lines at the top of `run_hpc.sh`.

**If the GPU nodes have no internet:** copy `data/qwen3-asr/` along with the code (the notebooks then download
no audio), and fetch the models once on a node that has internet:

    uv sync --frozen
    export HF_HOME=$PWD/finetuning/data/hf-cache
    uv run hf download Qwen/Qwen3-ASR-0.6B
    uv run hf download openai/whisper-medium --include "*.json" "*.txt" "model.safetensors"
    uv run hf download algerian-nlp/EL-ANKA

Then submit the job with `HF_HUB_OFFLINE=1` set.

**What to send back:** `finetuning/outputs/` (`qwen3-asr-darija/run1/merged/`, `adapter/`, `results.json`,
`comparison.json`), the two executed notebooks and the job log. The `checkpoint-*` folders can be left out.

The Voice213 API part of `compare_models.ipynb` is skipped there (no API key is sent); run that notebook
again locally to add the API's score.

## Notebooks

| Notebook | What it does |
|---|---|
| `STT.ipynb` | First tests of Whisper-large-v3, EL-ANKA and Jais-ASR |
| `qwen3_asr_lora.ipynb` | LoRA fine-tuning of Qwen3-ASR on Algerian Darija (the khasbhaSTT approach). Runs locally on an 8 GB GPU, on Google Colab, or on an HPC (`run_hpc.sh`) |
| `compare_models.ipynb` | Scores base Qwen3-ASR, our fine-tuned model, EL-ANKA and the Voice213 API on the same Casablanca test clips, and shows their transcripts of `data/assets/` |

See `DATASETS.md` for the datasets we can train and evaluate on.
