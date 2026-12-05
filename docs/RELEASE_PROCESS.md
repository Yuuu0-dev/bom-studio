# 发布流程（Release Process）

> 目标：每个交付版本都可回溯——从 exe 可反查源码 commit，从 commit 可对应 GitHub Release 与飞书知识库记录。
> 版本命名：`BOMStudio_v{MAJOR}.{MINOR}.{PATCH}[-rc{N}]_win64.exe`（见 `app/version.py` 单一真相源）。

---

## 0. 前置条件

1. **认证就绪**（PRD Q5）：`gh auth login` 完成、飞书知识库写权限可用。未认证时先交付本地可执行版本，归档挂起。
2. **回归通过**：`python -m pytest tests/ -v` 全部通过，无 Known Issues 阻断。
3. **只读原件未被改动**：`01_原始材料/003/` 保持只读。
4. **版本号已确定**：按 `docs/CHANGELOG.md` 约定（新功能 MINOR+1 / Bug 修复 PATCH+1 / 架构重构 MAJOR+1）。

---

## 1. 本地构建

```bash
# 1) 确认版本号（version.py 是唯一真相源，CLI/UI/manifest 都读它）
python main.py --version

# 2) 编译检查
python -m compileall -q app main.py

# 3) 端到端冒烟（构造样本，输出到 tests/out/ 临时目录）
python main.py --cli tests/synthetic_BOM_cases.xls --out tests/out --no-formula

# 4) 打包单文件 exe
scripts\一键打包.bat
# 产物：releases/BOMStudio_v1.0.0_win64.exe
```

打包配置见 `build.spec`：`onefile=True`、`console=False`、`hiddenimports` 含 pythonnet/openpyxl/xlrd、`excludes` 剔除 pytest。

---

## 2. 生成 release_manifest.json

在 `releases/` 生成清单（字段见 ARCH §8.4）：

```json
{
  "version": "1.0.0",
  "file": "BOMStudio_v1.0.0_win64.exe",
  "sha256": "<exe 的 SHA256>",
  "size_bytes": 0,
  "build_time_iso": "2026-12-05T00:00:00+08:00",
  "python": "3.13.14",
  "commit": "<git rev-parse HEAD>",
  "notes": "v1.0.0 首版，覆盖 R01-R14"
}
```

计算 sha256：

```bash
certutil -hashfile releases\BOMStudio_v1.0.0_win64.exe SHA256
```

`commit` 必须与 Release tag 一一对应，保证任意 exe 可反查源码。

---

## 3. Git 提交与打标

```bash
git add -A
git commit -m "release: v1.0.0 首版交付"
git tag -a v1.0.0 -m "BOM Studio v1.0.0"
git push origin main
git push origin v1.0.0
```

---

## 4. 创建 GitHub Release

1. 打开 https://github.com/Yuuu0-dev/bom-studio/releases → Draft a new release。
2. Tag 选择 `v1.0.0`（仓库已授权创建）。
3. Release Notes 模板：

```markdown
## 变更点
- <摘自 docs/CHANGELOG.md 本版本 Added/Changed/Fixed>

## 验收清单
- pytest 全绿（<passed>/<total>）
- 样本逐行核对 R01–R14 通过

## 样本核对结果
- 构造样本：9 主供 / 1 替代 / A-B 分段 / 序号 1..9 / 用量=位号数

## 校验
- sha256: <值>
- commit: <值>
```

4. 上传附件：`BOMStudio_v1.0.0_win64.exe` + `releases/release_manifest.json`。

---

## 5. 飞书知识库同步

1. 打开 `09_BOM整理工具.md`（飞书 wiki：https://rcn5ch61f4jf.feishu.cn/wiki/MtD3wbDmTi6jBlkIwW4cnn84nbe）。
2. 在版本表追加一行：

   `版本号 | 日期 | GitHub Release URL | sha256 | 变更摘要`

3. 飞书与 GitHub 指向**同一版本**与同一 sha256。

---

## 6. 回滚

- 删除/撤销 GitHub Release 与 tag（保留 commit 历史）。
- 飞书版本表标记该行“已撤回”并说明原因。
- `docs/CHANGELOG.md` 增加 `[1.0.1]` 修复条目，走 PATCH 流程重新发布。

---

## 7. 发布检查清单（勾选后归档）

- [ ] `python main.py --version` 输出版本号正确
- [ ] `python -m pytest tests/ -v` 全绿
- [ ] exe 双击免安装可启动 GUI
- [ ] `--cli` / `.bat` 兜底通道产出正确
- [ ] manifest 的 sha256/commit 与 Release 一致
- [ ] 飞书版本表已同步
- [ ] 只读原件未被改动
