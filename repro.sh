#!/bin/sh
# 一条命令自检 —— 转调 reproduce.py，macOS/Linux/Git Bash 下 ./repro.sh 即可
set -eu
cd "$(dirname "$0")"
exec "${PYTHON:-python3}" reproduce.py "$@"
