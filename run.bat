@echo off
rem Quick start without building an exe (needs Python 3.11+ on PATH)
cd /d %~dp0
if not exist .venv python -m venv .venv
.venv\Scripts\python -m pip install -q -r requirements.txt
set PYTHONPATH=src
.venv\Scripts\python -m sai_agent %*
