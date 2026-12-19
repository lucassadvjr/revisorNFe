@echo off
setlocal
cd /d "%~dp0"
rem Compartilha o painel na rede do Radmin VPN (IP 26.x.x.x). Veja "Painel na rede (Radmin VPN)" no README.
rem Contingencia: REVISOR_IP_REDE escolhe outro IP (ex.: rede do escritorio); sem rede, abre so nesta maquina.
if "%REVISOR_SENHA_REDE%"=="" (
    echo Senha de rede nao definida: abrindo o painel so nesta maquina.
    echo Para compartilhar, defina uma vez: setx REVISOR_SENHA_REDE "sua-senha-com-10-ou-mais-caracteres"
    goto local
)
set IP_REDE=%REVISOR_IP_REDE%
if "%IP_REDE%"=="" for /f "usebackq delims=" %%i in (`powershell -NoProfile -Command "(Get-NetIPAddress -AddressFamily IPv4 | Where-Object IPAddress -like '26.*' | Select-Object -First 1).IPAddress"`) do set IP_REDE=%%i
if "%IP_REDE%"=="" (
    echo Radmin VPN indisponivel: abrindo o painel so nesta maquina ^(modo de contingencia^).
    echo As decisoes por produto seguem pelo Turso quando houver internet; sem internet, ficam na fila e sobem depois.
    goto local
)
echo Outras maquinas: abram http://%IP_REDE%:8771/ e entrem com a senha.
echo Mantenha esta janela aberta enquanto usar o revisor.
python -u painel.py --porta 8771 --banco piloto.sqlite3 --rede %IP_REDE%
if errorlevel 1 pause
exit /b
:local
call "%~dp0Iniciar-Revisor.cmd"
