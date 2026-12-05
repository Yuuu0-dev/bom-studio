@echo off
chcp 65001 >nul
setlocal
set "ROOT=%~dp0.."
set "SRC=%~1"
set "OUT=%USERPROFILE%\Desktop"

if "%SRC%"=="" (
  echo 用法：把 xls/xlsx 文件拖到本脚本图标上即可整理导出。
  echo 也可以运行：python "%ROOT%\main.py" --cli 文件.xls
  exit /b 1
)

if not exist "%SRC%" (
  echo 找不到该文件，请重新拖入。
  exit /b 1
)

echo 正在整理：%SRC%
if exist "%ROOT%\releases\BOMStudio_v1.0.0_win64.exe" (
  "%ROOT%\releases\BOMStudio_v1.0.0_win64.exe" --cli "%SRC%" --out "%OUT%"
) else (
  python "%ROOT%\main.py" --cli "%SRC%" --out "%OUT%"
)

if errorlevel 1 (
  echo 整理失败，请查看上方错误提示或 logs\bomstudio.log。
  exit /b 1
)

echo 已导出到桌面：%OUT%
endlocal
