@echo off
setlocal
cd /d "%~dp0"
rem Compartilha o painel na rede do Radmin VPN (IP 26.x.x.x). Veja "Painel na rede (Radmin VPN)" no README.
if "%REVISOR_SENHA_REDE%"=="" (
    echo Defina a senha uma vez com: setx REVISOR_SENHA_REDE "sua-senha-com-10-ou-mais-caracteres"
    echo Depois feche e abra esta janela de novo.
    pause
    exit /b 1
)
for /f "usebackq delims=" %%i in (`powershell -NoProfile -Command "(Get-NetIPAddress -AddressFamily IPv4 | Where-Object IPAddress -like '26.*' | Select-Object -First 1).IPAddress"`) do set IP_RADMIN=%%i
if "%IP_RADMIN%"=="" (
    echo Radmin VPN nao encontrado: conecte a rede no Radmin e tente de novo.
    pause
    exit /b 1
)
echo Outras maquinas do Radmin: abram http://%IP_RADMIN%:8771/ e entrem com a senha.
echo Mantenha esta janela aberta enquanto usar o revisor.
python -u painel.py --porta 8771 --banco piloto.sqlite3 --rede %IP_RADMIN%
if errorlevel 1 pause
