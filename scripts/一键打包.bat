@echo off
chcp 65001 >nul
setlocal
set "ROOT=%~dp0.."
cd /d "%ROOT%"

echo [1/3] 清理并生成单文件 exe ...
pyinstaller build.spec --clean --noconfirm
if errorlevel 1 (
  echo 打包失败，请检查 Python/PyInstaller 环境。
  exit /b 1
)

echo [2/3] 复制产物到 releases ...
if not exist releases mkdir releases
for /f "delims=" %%v in ('python -c "from app.version import VERSION; print(VERSION)"') do set "VER=%%v"
copy /Y "dist\BOMStudio_v%VER%_win64.exe" "releases\BOMStudio_v%VER%_win64.exe" >nul
if errorlevel 1 (
  echo 未找到 exe 产物，请确认 build.spec 的 name 配置。
  exit /b 1
)

echo [3/3] 生成 release_manifest.json ...
python -c "import hashlib,json,pathlib,datetime; v='%VER%'; p=pathlib.Path('releases')/('BOMStudio_v'+v+'_win64.exe'); h=hashlib.sha256(p.read_bytes()).hexdigest(); m={'version':v,'file':p.name,'sha256':h,'size_bytes':p.stat().st_size,'build_time_iso':datetime.datetime.now().isoformat(timespec='seconds'),'python':'3.13.14','commit':'','notes':'BOM Studio v1.0 首版：位号规范化/序号用量重算/A-B 面分段/一供二供/公式增强校验'}; (pathlib.Path('releases')/'release_manifest.json').write_text(json.dumps(m,ensure_ascii=False,indent=2),encoding='utf-8')"

echo 完成：releases\BOMStudio_v%VER%_win64.exe
endlocal
