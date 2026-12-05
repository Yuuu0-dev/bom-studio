# 版本记录（可回溯）

> 每个版本对应一个 Git tag 与 GitHub Release；exe 以版本号命名，可从 Release 下载。
> 命名规范：`BOMStudio_v{MAJOR}.{MINOR}.{PATCH}_双环境通用版.zip`

---

## v1.0.1（2026-12-05）

- 状态：待用户验收（双环境通用交付包）
- 交付物：`02_过程草稿/BOMStudio_v1.0.1_双环境通用版.zip`
- **Added**
  - `portable/` 双环境通用包：白名单 `runtime/python.exe`（3.12.10）+ `support/`（app、main.py、worker.py、vendor）+ 顶层启动器 `BOMStudio.exe`。
  - `support/worker.py`：所有 xls/xlsx 读写收敛到白名单 python.exe 子进程，stdout 以 JSON 回传计数与导出路径（不输出物料明细）。
  - `launcher.py`：纯标准库启动器，原生选文件对话框 / `--cli` 参数转发；**自身绝不读取表格文件**。
  - `support/vendor/`：内联 openpyxl / xlrd / xlwt / et_xmlfile，脱离本机用户 site-packages 也可运行。
  - `portable/拖入整理.bat`，并更新 `scripts/拖入整理.bat` 优先调用白名单 runtime。
- **Changed**
  - `build.spec` 与启动器均为 `console=True`：CLI 参数与进度输出可见（此前误判为 argv 丢失，实为加密进程读不到明文）。
  - README 增加「加密电脑 / 未加密设备」两种用法与目录结构说明。
  - 原 PyInstaller 单文件 exe 保留为 `optional/` 备用，**仅适用于未加密设备**。
- **Fixed**
  - 企业加密电脑上单文件 exe 读加密清单得到密文（`88 7D 1C …`）报 E0002：改由白名单 python.exe 读取，真实样本可正常整理。
  - `ColumnInferencer` 负向排除把 `Qty/Quantity` 里的字母 y 误判为 Y 坐标，导致英文表头 QTY 列得分 0.08 → E2001；短字母 token 改为整词匹配。
  - 真实 AD 样本的纯数字子件编码、前置元信息行、合并区替代行、位号形态闸门等交付前阻断问题。
- 验收：`python -m pytest tests/ -q` → 105 passed；真实样本 84 主供 / 7 替代 / 5 签字跳过 / A-B 分段；构造样本 9 主供 / 1 替代。
- 关联文档：PRD_v1.md / ARCH_v1.md / QA_v1.md

---

## v1.0.0（2026-12-05）

- 状态：已实现，待用户验收
- 内容：位号区间解析与升序合并、英文逗号、序号重排、一二供替代料、合并单元格、代号/用量双路约束、A/B 面识别、xls/xlsx 魔数识别、GUI 拖入、PyInstaller 单文件 exe
- 需求覆盖：R01–R14（P0 全部）
- 关联文档：PRD_v1.md / ARCH_v1.md / QA_v1.md
- 飞书：https://rcn5ch61f4jf.feishu.cn/wiki/MtD3wbDmTi6jBlkIwW4cnn84nbe
- GitHub Release：待授权后创建

---

## 版本约定

| 类型 | 触发 | 版本号变化 |
|---|---|---|
| 新功能 | 新增 R 需求或新能力 | MINOR +1 |
| Bug 修复 | 修复验收/回归发现的问题 | PATCH +1 |
| 架构重构 | 模块结构或数据模型变化 | MAJOR +1 |
| 文档更新 | 仅 PRD/架构/知识库更新 | 文档版本号 +1，exe 不变 |

每次发版必须：① 更新本文件；② Git commit + tag；③ 推送 GitHub Release 并附 exe；④ 同步飞书知识库 09 文档与进度表。
