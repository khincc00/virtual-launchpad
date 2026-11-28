@echo off
rem Virtual Launchpad - jalankan installer (klik dua kali, atau: install.bat -Uninstall)
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0install.ps1" %*
