@echo off
setlocal
cd /d "%~dp0"
python -c "import json, urllib.request; r=json.load(urllib.request.urlopen('http://127.0.0.1:8771/api/configuracao-ia',timeout=2)); assert 'gemini_padrao' in r" >nul 2>&1
if not errorlevel 1 (
    start "" "http://127.0.0.1:8771/"
    exit /b 0
)
echo Mantenha esta janela aberta enquanto usar o revisor.
python -u painel.py --porta 8771 --banco piloto.sqlite3
if errorlevel 1 pause
