@echo off
echo Avvio Jarvis...
cd /d "%~dp0backend"

if not exist ".venv\Scripts\activate.bat" (
    echo Creo ambiente virtuale...
    python -m venv .venv
)

call .venv\Scripts\activate.bat

echo Installo dipendenze...
pip install -r requirements.txt -q

if not exist ".env" (
    echo.
    echo ATTENZIONE: Crea il file backend\.env con la tua API key Anthropic:
    echo ANTHROPIC_API_KEY=sk-ant-...
    echo.
    pause
    exit /b 1
)

echo.
echo Jarvis avviato su http://localhost:8000
echo Premi CTRL+C per fermare
echo.
python -m uvicorn main:app --host 0.0.0.0 --port 8000 --reload
