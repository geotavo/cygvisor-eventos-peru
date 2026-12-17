@echo off
setlocal
set "QGIS_PY=C:\Program Files\QGIS 3.44.15\apps\Python312\python.exe"
if exist "%QGIS_PY%" (
    "%QGIS_PY%" "%~dp0fetch_events.py" %*
) else (
    python "%~dp0fetch_events.py" %*
)
