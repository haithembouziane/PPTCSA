#!/bin/bash
# Runs the fine-tuning notebook, then the comparison notebook, with no browser.
# From STT-Model/:   sbatch finetuning/run_hpc.sh     (SLURM)
#              or:   bash finetuning/run_hpc.sh       (directly on a GPU node)
# The executed notebooks, with all their outputs, replace the originals; the model goes to finetuning/outputs/.
#SBATCH --job-name=qwen3-asr-darija
#SBATCH --gres=gpu:1
#SBATCH --cpus-per-task=8
#SBATCH --mem=32G
#SBATCH --time=06:00:00
#SBATCH --output=qwen3-asr-darija-%j.log
# Add the partition or account lines your cluster needs here, e.g.  #SBATCH --partition=gpu
set -euo pipefail

[ -f pyproject.toml ] || { echo "Run this from STT-Model/ (the folder with pyproject.toml)"; exit 1; }
export HF_HOME="${HF_HOME:-$PWD/finetuning/data/hf-cache}"   # model weights next to the data, not in a small home quota
export HF_HUB_DOWNLOAD_TIMEOUT=60                              # the default 10 s timed out on the dataset downloads

nvidia-smi
uv sync --frozen   # installs the exact versions in uv.lock, and Python 3.14 if missing
for nb in qwen3_asr_lora compare_models; do
    echo "=== $nb ($(date))"
    uv run --frozen jupyter nbconvert --to notebook --execute --inplace \
        --ExecutePreprocessor.timeout=-1 "finetuning/notebooks/$nb.ipynb"
done
echo "=== done ($(date)): results in finetuning/outputs/"
