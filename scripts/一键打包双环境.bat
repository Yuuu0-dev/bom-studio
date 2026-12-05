@echo off
chcp 65001 >nul
setlocal
set "ROOT=%~dp0.."
cd /d "%ROOT%"

echo [1/4] 构建顶层启动器（console=False GUI 面板版，零第三方依赖）...
python -m PyInstaller portable\launcher.spec --clean --noconfirm --distpath portable\launcher_dist --workpath portable\launcher_build
if errorlevel 1 goto :fail
copy /Y "portable\launcher_dist\BOMStudio.exe" "portable\BOMStudio.exe" >nul

echo [2/4] 构建未加密环境备用单文件 exe...
python -m PyInstaller build.spec --clean --noconfirm
if errorlevel 1 goto :fail

echo [3/4] 生成双环境通用 zip 与 release_manifest.json...
python scripts\build_portable.py
if errorlevel 1 goto :fail

echo [4/4] 完成。产物：..\BOMStudio_v1.0.1_双环境通用版.zip
exit /b 0

:fail
echo 打包失败，请查看上方 PyInstaller / Python 输出。
exit /b 1
