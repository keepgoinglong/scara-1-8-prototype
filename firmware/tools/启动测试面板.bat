@echo off
chcp 936 >nul
title STM32 单轴步进测试面板
powershell.exe -NoExit -ExecutionPolicy Bypass -File "%~dp0serial_console.ps1"
