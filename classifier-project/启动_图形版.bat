@echo off
chcp 65001 >nul
cd /d "%~dp0"
set PYTHONUTF8=1
where py >nul 2>nul
if %errorlevel%==0 (
  start "" pyw "选题爆款预测器_图形版.pyw"
) else (
  start "" pythonw "选题爆款预测器_图形版.pyw"
)
