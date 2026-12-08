@echo off
chcp 65001 >nul
cd /d "%~dp0"
echo === Instalando o Assistente Fila Livre ===
echo.

set "PY="
where py >nul 2>nul && (py -3.12 --version >nul 2>nul && set "PY=py -3.12")
if not defined PY where py >nul 2>nul && (py -3.11 --version >nul 2>nul && set "PY=py -3.11")
if not defined PY where python >nul 2>nul && set "PY=python"
if not defined PY (
  echo Python nao encontrado. Instale o Python 3.11 ou 3.12 em https://www.python.org/downloads/
  echo e marque a opcao "Add python.exe to PATH" durante a instalacao.
  pause
  exit /b 1
)
%PY% --version

echo.
echo [1/4] Criando o ambiente virtual (.venv)...
%PY% -m venv .venv || goto erro
call .venv\Scripts\activate.bat

echo.
echo [2/4] Instalando as bibliotecas (pode levar alguns minutos)...
python -m pip install --upgrade pip
pip install -r requirements.txt || goto erro

echo.
echo [3/4] Criando o arquivo de configuracao...
if not exist .env copy .env.example .env >nul

echo.
echo [4/4] Baixando os modelos no Ollama...
where ollama >nul 2>nul
if errorlevel 1 (
  echo Ollama nao encontrado. Instale em https://ollama.com/download e depois rode:
  echo   .venv\Scripts\activate  e  python scripts\baixar_modelos.py
) else (
  python scripts\baixar_modelos.py
)

echo.
python scripts\verificar_ambiente.py
echo.
echo Para iniciar o sistema, de dois cliques em iniciar.bat
pause
exit /b 0

:erro
echo.
echo Algo deu errado na instalacao. Veja a mensagem acima.
pause
exit /b 1
