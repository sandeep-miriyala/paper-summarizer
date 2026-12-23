#!/bin/sh
set -e
cd "$(dirname "$0")"
command -v ollama >/dev/null || { echo "Install Ollama first: https://ollama.com"; exit 1; }
ollama pull llama3.1:8b
ollama pull nomic-embed-text
[ -d venv ] || python3 -m venv venv
./venv/bin/python -m pip install -r requirements.txt
./venv/bin/python -m streamlit run app.py --server.address localhost --browser.gatherUsageStats false
