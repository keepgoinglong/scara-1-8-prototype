@echo off
chcp 936 >nul
title SCARA ¿ØÖÆÃæ°å
start "" powershell.exe -NoProfile -ExecutionPolicy Bypass -WindowStyle Hidden -File "%~dp0robot_panel.ps1"
