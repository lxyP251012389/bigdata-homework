@echo off
cd /d "%~dp0"
set "PYTHONUTF8=1"
title 选题潜力初筛分类器（可运行版）

set "PY="
py -3.12 -c "import sklearn, pandas" >nul 2>&1 && set "PY=py -3.12"
if not defined PY (
  "C:/Users/lxy20/AppData/Local/Programs/Python/Python312/python.exe" -c "import sklearn, pandas" >nul 2>&1 && set "PY=C:/Users/lxy20/AppData/Local/Programs/Python/Python312/python.exe"
)
if not defined PY (
  python -c "import sklearn, pandas" >nul 2>&1 && set "PY=python"
)
if not defined PY (
  echo.
  echo [错误] 没有找到装好依赖的 Python 3.12。
  echo 请在 classifier-project 目录先执行：pip install -r requirements.txt
  echo.
  pause
  exit /b
)

if not "%~1"=="" goto withfile

:menu
cls
echo ============================================================
echo    选题潜力初筛分类器 · 可运行版（命令行）
echo    模型 M1 逻辑回归 · 训练集 999 条 / 27 位博主 · 阈值 0.45
echo ============================================================
echo.
echo   [1] 演示：用 4 条真实样本看预测结果（推荐先看这个）
echo   [2] 用示例账号历史跑一遍：data\示例_账号历史_A10.csv
echo   [3] 用自己的账号数据：把 CSV 文件拖到 启动分类器.bat 图标上
echo   [0] 退出
echo.
set "CH="
set /p "CH=请输入数字后按回车： "
if "%CH%"=="1" goto demo
if "%CH%"=="2" goto sample
if "%CH%"=="0" exit /b
goto menu

:demo
echo.
%PY% src\predict.py --demo
echo.
pause
exit /b

:sample
echo.
%PY% src\predict.py --history "data\示例_账号历史_A10.csv"
echo.
pause
exit /b

:withfile
echo.
if not exist "%~1" (
  echo [错误] 找不到文件：%~1
  echo.
  pause
  exit /b
)
%PY% src\predict.py --history "%~1"
echo.
pause
exit /b
