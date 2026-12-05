@echo off
chcp 65001 >nul
cd /d "%~dp0"
py -3 -m scara_host
if errorlevel 1 pause