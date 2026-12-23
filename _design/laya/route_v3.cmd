@echo off
cd /d "%~dp0"
".gpu\Scripts\python.exe" -X utf8 -u route_v3.py %*
