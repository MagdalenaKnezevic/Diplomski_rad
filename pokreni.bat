@echo off
REM Pokretanje aplikacije za strojno prevodjenje.
REM Dvoklik na ovu datoteku pokrece razvojni server.

cd /d "%~dp0"
echo Pokrecem aplikaciju za strojno prevodjenje...
echo Otvori u pregledniku: http://127.0.0.1:8000
echo (Za zaustavljanje pritisni Ctrl+C u ovom prozoru.)
echo.

"%~dp0venv\Scripts\python.exe" manage.py runserver 127.0.0.1:8000

pause
