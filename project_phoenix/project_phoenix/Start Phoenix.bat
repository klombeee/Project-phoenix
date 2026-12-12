@echo off
cd /d "%~dp0"
where pyw >nul 2>nul && (start "" pyw phoenix_launcher.pyw) || (start "" pythonw phoenix_launcher.pyw)
