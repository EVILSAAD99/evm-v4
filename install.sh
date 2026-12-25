#!/bin/bash
set -eu
cd "$(dirname "$0")"
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
[ -f .env ] || cp .env.example .env
chmod 600 .env
echo 'Configure .env, then run .venv/bin/python bot.py'
