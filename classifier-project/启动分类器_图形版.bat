@echo off
rem 选题潜力初筛分类器 · 图形版 启动器（双击打开图形界面，无黑窗）
rem 依次尝试：pyw -3.12 → 本机 Python312 的 pythonw.exe → pythonw（PATH 里）
cd /d "%~dp0"
set "LAUNCHER="
set "ARG1="
py -3.12 -c "import sklearn, pandas" >nul 2>&1
if not errorlevel 1 (set "LAUNCHER=pyw" & set "ARG1=-3.12" & goto run)
if exist "C:/Users/lxy20/AppData/Local/Programs/Python/Python312/pythonw.exe" (
  "C:/Users/lxy20/AppData/Local/Programs/Python/Python312/pythonw.exe" -c "import sklearn, pandas" >nul 2>&1
  if not errorlevel 1 (set "LAUNCHER=C:/Users/lxy20/AppData/Local/Programs/Python/Python312/pythonw.exe" & goto run)
)
pythonw -c "import sklearn, pandas" >nul 2>&1
if not errorlevel 1 (set "LAUNCHER=pythonw" & goto run)
echo 没有找到装好依赖（scikit-learn、pandas）的 Python 3.12。
echo 请先运行： py -3.12 -m pip install -r requirements.txt
echo 或者改用命令行版： 双击「启动分类器.bat」
pause
exit /b 1

:run
if "%ARG1%"=="" (
  start "" "%LAUNCHER%" "%~dp0分类器_图形版.pyw"
) else (
  start "" "%LAUNCHER%" %ARG1% "%~dp0分类器_图形版.pyw"
)
exit /b 0
