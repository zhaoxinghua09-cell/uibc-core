#!/bin/sh
set -e
python -m pip install -q -r requirements.txt
python verify.py --case cases/01-allow --out allow-receipt.json "$@"
python verify.py --case cases/04-tampered --out tampered-receipt.json "$@"
