@echo off
chcp 65001 >nul
setlocal
set "ROOT=%~dp0"
set "SRC=%~1"

if "%SRC%"=="" (
  echo 用法：把 .xls / .xlsx 文件拖到本脚本图标上即可整理。
  echo 也可双击 BOMStudio.exe 打开工具面板，或运行：
  echo   BOMStudio.exe --cli 文件.xls --out 输出目录
  exit /b 1
)

if not exist "%SRC%" (
  echo 找不到该文件，请重新拖入。
  exit /b 1
)

echo 正在整理（由白名单 runtime\python.exe 读取文件）：%SRC%
"%ROOT%runtime\python.exe" "%ROOT%support\main.py" --cli "%SRC%" --out "%ROOT%out"
if errorlevel 1 (
  echo 整理失败，请查看上方提示或 support\logs\bomstudio.log。
  exit /b 1
)

echo 已导出到：%ROOT%out
endlocal
