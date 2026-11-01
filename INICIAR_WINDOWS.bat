@echo off
cd /d "%~dp0"
if not exist .env (
  copy .env.example .env >nul
  echo Se creo .env. Introduce tu clave NUEVA de Gemini.
  notepad .env
)
if not exist .venv\Scripts\python.exe (
  py -3.12 -m venv .venv
  if errorlevel 1 (
    echo No se pudo crear .venv con Python 3.12.
    echo Instala Python 3.12 y vuelve a ejecutar, o sigue las instrucciones del README.
    pause
    exit /b 1
  )
)
call .venv\Scripts\activate.bat
python -m pip install -r requirements.txt
if errorlevel 1 (echo Error instalando dependencias & pause & exit /b 1)
python -m streamlit run app.py
pause
