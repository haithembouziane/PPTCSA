#!/bin/sh
# Runs compare_models.py with the project venv. LightGBM needs OpenMP (libomp);
# this uses the copy that scikit-learn ships, so nothing is installed system-wide.
cd "$(dirname "$0")/.." || exit 1
OMP_DIR=$(ls -d .venv/lib/python3*/site-packages/sklearn/.dylibs 2>/dev/null | head -1)
DYLD_LIBRARY_PATH="$PWD/$OMP_DIR" exec .venv/bin/python code/compare_models.py "$@"
