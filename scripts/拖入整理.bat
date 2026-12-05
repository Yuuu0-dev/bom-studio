@echo off
chcp 65001 >nul
setlocal
set "ROOT=%~dp0.."
set "SRC=%~1"
set "OUT=%USERPROFILE%\Desktop"

if "%SRC%"=="" (
  echo 用法：把 xls/xlsx 文件拖到本脚本图标上即可整理导出。
  echo 也可以运行：BOMStudio.exe --cli 文件.xls --out 输出目录
  exit /b 1
)

if not exist "%SRC%" (
  echo 找不到该文件，请重新拖入。
  exit /b 1
)

echo 正在整理：%SRC%
rem 优先走双环境通用包的白名单 runtime\python.exe：
rem 企业加密电脑按进程白名单放行，只有该进程读取加密清单才能拿到明文。
if exist "%ROOT%\portable\runtime\python.exe" (
  "%ROOT%\portable\runtime\python.exe" "%ROOT%\portable\support\main.py" --cli "%SRC%" --out "%OUT%"
) else if exist "%ROOT%\dist\BOMStudio_v1.0.1_win64.exe" (
  "%ROOT%\dist\BOMStudio_v1.0.1_win64.exe" --cli "%SRC%" --out "%OUT%"
) else (
  python "%ROOT%\main.py" --cli "%SRC%" --out "%OUT%"
)

if errorlevel 1 (
  echo 整理失败，请查看上方错误提示或 logs\bomstudio.log。
  exit /b 1
)

echo 已导出到桌面：%OUT%
endlocal
