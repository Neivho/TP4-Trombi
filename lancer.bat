@echo off
cd /d "%~dp0"
where uv >nul 2>nul
if errorlevel 1 (
    echo uv n'est pas installe. Suis les instructions dans README.md.
    pause
    exit /b 1
)
uv run --locked python web_app.py
if errorlevel 1 pause
