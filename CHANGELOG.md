# 版本记录（可回溯）

> 每个版本对应一个 Git tag 与 GitHub Release；exe 以版本号命名，可从 Release 下载。
> 命名规范：`BOMStudio_v{MAJOR}.{MINOR}.{PATCH}_portable.exe`

---

## v1.0.0（计划 2026-12-05）

- 状态：开发中，待用户验收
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
