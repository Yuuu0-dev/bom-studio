# Changelog

所有值得注意的版本变更都记录在本文件。
格式遵循 [Keep a Changelog](https://keepachangelog.com/zh-CN/1.1.0/)，版本号遵循 [语义化版本](https://semver.org/lang/zh-CN/)。

> 工程根目录另有 `CHANGELOG.md`（版本总表 / 飞书 + Release 索引）；本文件记录**逐版本详细变更**，两者以版本号对应。

---

## [未发布]

### Added
- 自动化测试套件（`tests/`）：`test_refdes.py` / `test_column_inferencer.py` / `test_side_segmenter.py` / `test_alt_linker.py` / `test_pipeline.py`，覆盖 ARCH §10 的 R02–R11 验收映射。
- 构造样本 `tests/synthetic_BOM_cases.xls`（9 主供 / 1 替代 / A-B 双段），不含真实物料数据。
- 工程文档 `docs/USER_GUIDE.md`、`docs/RELEASE_PROCESS.md`。

### Fixed
- （待修复）英文 QTY 表头 `Qty` / `Quantity` 因负向单字母 token `Y` 子串误命中被降权，导致列推断抛 E2001。详见 QA 回归报告，修复后更新本条与版本号。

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

[未发布]: https://github.com/Yuuu0-dev/bom-studio/compare/v1.0.0...HEAD
[1.0.0]: https://github.com/Yuuu0-dev/bom-studio/releases/tag/v1.0.0
