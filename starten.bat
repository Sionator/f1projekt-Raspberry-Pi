@echo off
cd /d "%~dp0"
call venv\Scripts\activate.bat
echo F1 Pit Wall startet... (Fenster offen lassen, Ctrl+C zum Beenden)
rem Browser nach 3 Sekunden oeffnen, wenn der Server laeuft
start "" cmd /c "timeout /t 3 >nul & start http://localhost:5000"
python app.py
pause
