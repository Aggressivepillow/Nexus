@echo off
echo Building Star Citizen AI EXE...
pip install pyinstaller --quiet
pyinstaller --onefile --name "StarCitizenAI" sc_ai_windows_launcher.py
echo.
echo Done. EXE is in the dist folder.
echo Copy StarCitizenAI.exe + all .py files + the knowledge base into one folder to run.
pause
