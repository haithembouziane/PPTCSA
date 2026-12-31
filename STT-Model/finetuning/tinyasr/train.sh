#!/usr/bin/env bash
# Fine-tunes TinyASR's Arabic model as ar-DZ on cached clips (Kahwa from qwen3_asr_lora.ipynb, or the unused
# Casablanca validation clips from fetch_casablanca.py), exports the
# result as a .tzf model file and scores it on Casablanca (Algeria) validation and test.
# From STT-Model/finetuning/tinyasr/, after setup.sh:   bash train.sh
# Settings can be overridden: NAME=lr05 LR_SCALE=0.05 bash train.sh. Finished steps are skipped on a re-run.
set -euo pipefail
cd "$(dirname "$0")"
NAME=${NAME:-run1}
TRAIN=${TRAIN:-train-4000}         # cached split to train on: train-4000 (Kahwa) or valrest-all (fetch_casablanca.py)
LR_SCALE=${LR_SCALE:-0.1}          # x the trainer's from-scratch peak LR 0.045; 0.1 = icefall's Zipformer fine-tune LR
STEPS=${STEPS:-1000}               # optimizer steps; 540 = one pass over the 18 h at MAX_DURATION=120
COOLDOWN=${COOLDOWN:-300}          # last steps, LR going linearly to ~0 (the checkpoints averaged come from here)
MAX_DURATION=${MAX_DURATION:-120}  # seconds of audio per batch: 120 fits 8 GB (6.2 GB peak); about 1200 on 80 GB
SAVE_EVERY=${SAVE_EVERY:-100}      # also the validation interval; at least the recipe's average-period (25)
AVERAGE=${AVERAGE:-3}              # checkpoints averaged into the exported model
START=2000                         # past the trainer's 2000-step loss warm-up, which weights the 2 new heads 10x
LIB_REV=b7d623af542d6100cbe0e982bf69ca36dbc5fe83     # github.com/k2-fsa/icefall
MODEL_REV=0b8ad96c026b90e3d47e20fa2b3d7b0c87a68239   # huggingface.co/TelegramMessenger/TinyASR, as setup.sh

B="$PWD/build"; T="$B/hf/train"; CKPT="$B/hf/checkpoints/float32/ar"; EXP="$B/exp/$NAME"
# The Arabic pack's 12 language codes in its order (ar_dz = ar-DZ is slot 6); all share the one ar token block.
LANGS=ar,ar_eg,ar_lev,ar_gulf,ar_iq,ar_ma,ar_dz,ar_tn,ar_ly,ar_sd,ar_ye,ar_mr
export V5_LANGS=$LANGS V5_TOK_SIZE=1024 V5_OWN_PIECES=$LANGS V5_LANG_DEC=1 V5_VALID_INTERVAL=$SAVE_EVERY
export V5_TOK_ALIAS=en:ar,$(tr , '\n' <<< "$LANGS" | grep _ | sed 's/$/:ar/' | paste -sd,)
export PYTHONPATH="$T/support" PYTHONWARNINGS=ignore
[ -f "$B/libtinyasr.so" ] || { echo "Run setup.sh first"; exit 1; }

# 1. Training code + Arabic float32 checkpoint (pinned), icefall (pinned), our fixes to the training code.
if [ ! -f "$T/.patched" ]; then
  uv run hf download TelegramMessenger/TinyASR --revision "$MODEL_REV" --local-dir "$B/hf" \
    --include "train/*" "checkpoints/float32/ar/*"
  patch -p1 -d "$T" < trainer.patch && touch "$T/.patched"
fi
if [ ! -d "$B/icefall" ]; then
  git init -q "$B/icefall" && git -C "$B/icefall" fetch -q --depth 1 https://github.com/k2-fsa/icefall.git "$LIB_REV"
  git -C "$B/icefall" checkout -q FETCH_HEAD
fi

# 2. Data, labelled ar_dz. val-200 is the trainer's validation set and is scored; it is never trained on.
uv run python prepare_data.py ../data/qwen3-asr "$CKPT/tokenizer" "$B/data" ar_dz "$TRAIN:$TRAIN" val-200:valid

# 3. Train. Starting at step START (not --partial-init, which restarts at 0) keeps the loss weights and LR past
#    their warm-up; the 2 training-only heads the shipped checkpoint lacks start from random (icefall loads non-strict).
if [ ! -f "$EXP/epoch-1.pt" ]; then
  uv run python "$T/run.py" --icefall-root "$B/icefall" --config recipe.json --exp-dir "$EXP" \
    --init "$CKPT/model.dequantized.safetensors" --tok-dir "$CKPT/tokenizer" --mix "$B/data/$TRAIN.mix.json" \
    --dev "$B/data/valid.jsonl.gz" --langs "$LANGS" --gpus 0 --start-step $START --end-step $((START + STEPS)) \
    --cooldown "$COOLDOWN" --lr-scale "$LR_SCALE" --max-duration "$MAX_DURATION" --save-every "$SAVE_EVERY"
fi

# 4. Average the last checkpoints, export (INT4 like ar.tzf), score.
mapfile -t LAST < <(ls "$EXP"/checkpoint-*.pt | sort -V | grep -v "checkpoint-$START.pt" | tail -n "$AVERAGE")
[ -f "$EXP/$NAME.tzf" ] || uv run python export.py "$EXP/$NAME.tzf" "${LAST[@]}"
for split in val-200 test-all; do
  [ -f "$EXP/$split.json" ] || uv run python evaluate.py "$EXP/$NAME.tzf" "$split" "$EXP/$split.json"
done
grep -h '"wer"\|"cer"' "$EXP"/val-200.json "$EXP"/test-all.json | paste - - | sed "s/^/$NAME /"
