# Changelog

所有值得注意的版本变更都记录在本文件。
格式遵循 [Keep a Changelog](https://keepachangelog.com/zh-CN/1.1.0/)，版本号遵循 [语义化版本](https://semver.org/lang/zh-CN/)。

> 工程根目录另有 `CHANGELOG.md`（版本总表 / 飞书 + Release 索引）；本文件记录**逐版本详细变更**，两者以版本号对应。

---

## [1.0.1] - 2026-12-05

### Added
- **便携 runtime 双环境支持**：企业加密电脑按进程白名单放行读写，交付
  `portable/` 形态（白名单 `runtime/python.exe` 3.12.10 + `support/app/` 纯文本源码
  + `main.py` + `拖入整理.bat`），与单文件 exe 共用同一份逻辑。
- `docs/USER_GUIDE.md` 新增第 4 节「加密电脑 / 未加密设备双环境使用」：
  两种交付形态对照、加密电脑操作步骤、GUI 诚实边界（便携 runtime 无 pywebview/
  clr/tkinter，必须走 CLI/.bat）、以及「如何确认读文件走的是白名单进程」4 种方法。
- `tests/test_portable_runtime.py`：6 个用例，用白名单 3.12 runtime 以子进程方式
  跑全套测试与真实样本 CLI，验证版本、依赖、全模块 import、语法/API 兼容。
- `tests/conftest.py` 增加可选环境变量 `BOMSTUDIO_APP_ROOT`，让同一套测试可切换
  导入 portable 源码；缺省行为不变（系统 3.13 回归不受影响）。

### Fixed
- 英文 QTY 表头 `Qty` / `Quantity` / `Basic Qty` 因负向单字母 token `Y` 子串误命中
  被降权，导致列推断抛 E2001 → 改为单字母 ASCII token 全词匹配（工程师修复）。
- `test_portable_runtime.py` 内层 `pytest.main()` 递归收集自身导致第三层
  `ModuleNotFoundError: pytest` → 内层 `--ignore` 自身文件（QA 自修测试 Bug）。

### Verified（QA 兼容性结论：可发布）
- Python 3.12.10 白名单 runtime 全套回归：**105 passed**（导入 portable 源码）。
- 系统 Python 3.13.14 全套回归：**111 passed**。
- 真实样本 CLI（3.12）：84 主供 / 7 替代 / 5 签字跳过 / A-B 两段 /
  序号 1..84 / 用量=位号数 / `C41-C45`、`R67-R70` 区间保留 / 导出到新文件。
- 3.12 vs 3.13 差异全兼容：`from __future__ annotations`、PEP604 `|` 注解、
  dataclass、ExceptionGroup、`str.removeprefix/removesuffix`、typing、
  openpyxl 3.1.5 `FormulaRule`/`DataValidation`、xlrd 2.0.2 `formatting_info`
  （两环境 openpyxl/xlrd 版本一致）。
- 边界：便携 runtime 无 GUI 依赖，加密电脑必须走 `--cli` / `.bat` 通道。

---

## [未发布]

### Added
- 自动化测试套件（`tests/`）：`test_refdes.py` / `test_column_inferencer.py` /
  `test_side_segmenter.py` / `test_alt_linker.py` / `test_pipeline.py`，
  覆盖 ARCH §10 的 R02–R11 验收映射。
- 构造样本 `tests/synthetic_BOM_cases.xls`（9 主供 / 1 替代 / A-B 双段），
  不含真实物料数据。
- 工程文档 `docs/USER_GUIDE.md`、`docs/RELEASE_PROCESS.md`。

---

## [1.0.0] - 2026-12-05

### Added
- 位号引擎：区间展开（`C33-C35`）、自然升序、连续 ≥3 合并区间、中英文逗号/顿号/全角空格规范化、去重与幂等（`app/core/refdes.py`、`app/models.py::RefDesSet`）。
- 列语义推断：按内容不变量打分，表头仅弱提示；序号/编码/单价/坐标列对“用量”硬性负向排除（`app/core/column_inferencer.py`）。
- 合并单元格解析：只填空不覆盖，识别 TITLE / SIGNATURE / META 行（`app/core/merged_resolver.py`）。
- A/B 面分段：标题行 → 备注列 → PCB 层兜底三级优先，冲突取标题并发 W9002，签字行排除（`app/core/side_segmenter.py`）。
- 替代料关联：仅认“空序号 + 空代号 + 非空编码”跟随主供，一供 → 二供顺序，替代行不占号（`app/core/alt_linker.py`）。
- 序号重排与用量重算：序号 1..N 连续，用量 = 位号数，替代行置 0（`app/core/renumber.py`）。
- 约束引擎：工具内强校验（W9001/W9004）+ 可选 Excel 公式增强规格（B/I/J/K/L/M/N/O 列、数据验证、条件格式、变更哨兵）（`app/core/constraints.py`）。
- 服务编排与导出：`BomStudioService.process()` / `export()`，静态写出与公式增强两种模式，硬断言输出路径不等于源路径（`app/core/pipeline.py`、`app/export/bom_writer.py`）。
- 魔数识别：按文件头 OLE2 / ZIP 判定真实格式，文件名前导空格与后缀写错均按内容识别（`app/core/format_detector.py`）。
- 三通道入口：pywebview GUI、`--cli` 命令行、`scripts/拖入整理.bat` 兜底，共用同一服务（`main.py`、`app/cli.py`、`app/ui/`）。
- 统一错误码与中文文案（`app/errors.py`），日志只记计数/码/路径不记物料明细（`app/logging_conf.py`）。

### Changed
- 输出统一新建 xlsx（`<原文件名去空格>_整理_v1.xlsx`），不复制合并区，平铺值避免错列。

### Notes
- 需求覆盖 R01–R14（P0 全部）；R15 插件/贴片后置排序为 v1.1 候选。
- 只读原件 `01_原始材料/003/` 全程未被写入。

---

[未发布]: https://github.com/Yuuu0-dev/bom-studio/compare/v1.0.1...HEAD
[1.0.1]: https://github.com/Yuuu0-dev/bom-studio/releases/tag/v1.0.1
[1.0.0]: https://github.com/Yuuu0-dev/bom-studio/releases/tag/v1.0.0
