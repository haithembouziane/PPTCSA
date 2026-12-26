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

## Setup (local)

The packages are in `../pyproject.toml`. From `STT-Model/`:

    uv sync

Then open a notebook with `STT-Model/.venv` as the Jupyter kernel.

`qwen-asr` pins `transformers==4.57.6` and `accelerate==1.12.0`, so the project stays on those versions
(and on `huggingface-hub` below 1.0) until `qwen-asr` is updated.

## Notebooks

| Notebook | What it does |
|---|---|
| `STT.ipynb` | First tests of Whisper-large-v3, EL-ANKA and Jais-ASR |
| `qwen3_asr_lora.ipynb` | LoRA fine-tuning of Qwen3-ASR on Algerian Darija (the khasbhaSTT approach). Runs locally on an 8 GB GPU, or on Google Colab |

See `DATASETS.md` for the datasets we can train and evaluate on.
