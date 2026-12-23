@echo off
cd /d "%~dp0"
where ollama >nul 2>nul || (echo Install Ollama first: https://ollama.com & pause & exit /b 1)
where python >nul 2>nul || (echo Install Python 3.10+ first: https://python.org & pause & exit /b 1)
call ollama pull llama3.1:8b || (echo Could not download model. Is Ollama open? & pause & exit /b 1)
call ollama pull nomic-embed-text || (pause & exit /b 1)
if not exist venv python -m venv venv
venv\Scripts\python -m pip install -r requirements.txt || (pause & exit /b 1)
venv\Scripts\python -m streamlit run app.py --server.address localhost --browser.gatherUsageStats false
pause
