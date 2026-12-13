@echo off
D:
cd D:\discord-bot

D:\discord-bot\venv313\Scripts\python.exe -c "import keyboard" >nul 2>&1
if errorlevel 1 (
    echo [Launcher] Dang cai keyboard library...
    D:\discord-bot\venv313\Scripts\pip.exe install keyboard -q
)

D:\discord-bot\venv313\Scripts\python.exe launcher.py
if errorlevel 1 pause
