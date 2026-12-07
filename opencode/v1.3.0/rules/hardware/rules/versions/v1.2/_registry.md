# 规则模块登记表

> 本文件是规则库的**权威索引**：有哪些模块、各自版本、依赖关系、版本历史。
> 每次发版必须先更新本文件，再更新 `versions/vX.Y/` 快照。

**库版本：v1.2 ｜ 最近更新：2026-11-23（接入 Codex 分支）**

---

## 1. 模块登记

### 1.1 Trae 侧（硬约束）

| 模块 ID | 文件 | 模块名 | 版本 | 依赖 | 一句话职责 |
|---|---|---|---|---|---|
| T00 | `trae/T00_入口与总原则.md` | 入口与总原则 | v1.0 | — | 四条总原则与全库地图 |
| T01 | `trae/T01_启动顺序.md` | 启动顺序 | v1.0 | T00 | 每次任务必须先读什么、按什么顺序读 |
| T02 | `trae/T02_工作区边界.md` | 工作区边界 | v1.0 | T00 | 只能在哪里读写、什么绝不能动 |
| T03 | `trae/T03_目录约定.md` | 目录约定 | v1.0 | T02 | 目录职责与四区工作流 |
| T04 | `trae/T04_迭代与确认.md` | 迭代与确认 | v1.0 | T00 | 半自动改规则、冲突裁决、版本号 |
| T05 | `trae/T05_上下文接力.md` | 上下文接力 | v1.0 | T03 T04 | 上下文超限时不压缩、快照 + 新目录 |
| T06 | `trae/T06_质量与命名.md` | 质量与命名 | v1.0 | T00 | 不编造、交叉核对、命名规范 |

### 1.2 WorkBuddy 侧（规则与用法）

| 模块 ID | 文件 | 模块名 | 版本 | 依赖 | 一句话职责 |
|---|---|---|---|---|---|
| W00 | `workbuddy/W00_概览与用法.md` | 概览与用法 | v1.0 | T00 | 这套库是什么、怎么用、怎么维护 |
| W01 | `workbuddy/W01_任务启动流程.md` | 任务启动流程 | v1.0 | T01 | 接到任务后的五步启动 |
| W02 | `workbuddy/W02_四区工作流.md` | 四区工作流 | v1.0 | T03 | 原始材料→草稿→底稿→交付的推进 |
| W03 | `workbuddy/W03_领域Prompt路由.md` | 领域 Prompt 路由 | v1.0 | W01 | 七个领域 prompt 怎么选、怎么加载 |
| W04 | `workbuddy/W04_复盘与规则候选.md` | 复盘与规则候选 | v1.0 | T04 | 复盘模板、候选编号、确认流程 |
| W05 | `workbuddy/W05_交付与命名.md` | 交付与命名 | v1.0 | T06 | 交付物结构、命名、未决事项 |

### 1.3 Codex 侧（2026-11-23 扫描 `C:\Users\Administrator\.codex` 收录）

| 模块 ID | 名称 | 来源 | 版本 | 收录方式 |
|---|---|---|---|---|
| C00 | 规则来源总览 | `config.toml`、`rules/`、`skills/` | v1.0 | 摘要 |
| C01 | 执行策略白名单 | `rules/default.rules`（61 条，全 allow） | v1.0 | 统计摘要（不复制命令串） |
| C02 | 运行配置（脱敏） | `config.toml` | v1.0 | 摘要（密钥、令牌已隐去） |
| C10 | 架构分析 | `skills/schematic-architecture/SKILL.md` | v1.0 | 结构化摘要 |
| C11 | 电源审查 | `skills/schematic-power-review/SKILL.md` | v1.0 | 结构化摘要 |
| C12 | 信号审查 | `skills/schematic-signal-review/SKILL.md` | v1.0 | 结构化摘要 |
| C13 | 防护审查 | `skills/schematic-protection/SKILL.md` | v1.0 | 结构化摘要 |
| C14 | BOM 与规范审查 | `skills/schematic-bom-compliance/SKILL.md` | v1.0 | 结构化摘要 |
| C15 | 内置系统技能清单 | `skills/.system/` | v1.0 | 清单 |

> Codex 内容仅存于网页数据层，未在 `hardware/` 复制原始命令串与密钥。

### 1.4 三层信息架构（网页与本地文件的对应）

网页固定三层：**第一层 AI → 第二层 rules / prompt → 第三层 内容模块**。

| 层 | 网页节点 | 对应本地内容 |
|---|---|---|
| 1 | `Trae` | `trae/` 与 `prompts/` |
| 2 | `Trae / rules` | `rules/trae/T00–T06`（7 篇） |
| 2 | `Trae / prompt` | `prompts/_索引.md` + `01–07`（8 篇） |
| 1 | `WorkBuddy` | `workbuddy/` |
| 2 | `WorkBuddy / rules` | `W01 任务启动流程`、`W02 四区工作流`、`W04 复盘与规则候选` |
| 2 | `WorkBuddy / prompt` | `W00 概览与用法`、`W03 领域 Prompt 路由`、`W05 交付与命名` |
| 1 | `Codex` | `C:\Users\Administrator\.codex`（rules / config.toml / skills） |
| 2 | `Codex / rules` | C00–C02（3 篇） |
| 2 | `Codex / prompt` | C10–C15（6 篇，原理图审查技能 + 内置技能清单） |

**新增 AI 的接入方式**：建 `rules/<ai>/rules/` 与 `rules/<ai>/prompt/` 两个目录 → 各自写独立模块 → 在 1.1/1.2 表登记 → 在 `site/index.html` 的数据层 `LIBS` 增加同名对象 → 生成快照并发版。网页无需改结构。

---

## 2. 版本记录

| 库版本 | 日期 | 变更摘要 | 涉及模块 | 来源候选 | 快照目录 |
|---|---|---|---|---|---|
| v1.0 | 2026-11-23 | 首次把规则拆分为 Trae 侧 7 个模块 + WorkBuddy 侧 6 个模块，建立登记表、快照与网页版 | 全部（T00–T06、W00–W05） | 用户直接指令 | `versions/v1.0/` |
| v1.1 | 2026-11-23 | 网页重构为三层文件夹式结构（AI → rules/prompt → 内容），新增 Codex 预留位、居中阅读版式与图片处理；模块内容随层级重新编组 | 全部（内容未改写，按层级重新归组） | 用户直接指令 | `versions/v1.1/` |
| v1.2 | 2026-11-23 | 扫描 Codex 根目录并接入网页：新增 C00–C02（规则）、C10–C15（技能提示词）；登记表新增 1.3 节 | C00–C15 | 用户直接指令 | `versions/v1.2/` |

---

## 3. 模块文件头规范

每个模块文件第一行标题之后必须是元信息行：

```
> 模块 ID：T02 ｜ 版本：v1.0 ｜ 更新：2026-11-23 ｜ 归属：Trae 侧 ｜ 依赖：T00
```

- 修改模块内容 → 递增该模块版本号并更新日期。
- 新增模块 → 分配未使用编号，追加到第 1 节表格，并在依赖方文件里补引用。

---

## 4. 站点记录

| 项目 | 内容 |
|---|---|
| 源文件 | `hardware/rules/site/index.html` |
| 发布版本 | v1.2（Codex 分支接入） |
| Site 名称 | WorkBuddy Rules Library |
| Site ID | `37lemfnuferyft72cwa` |
| 访问地址 | `https://37lemfnuferyft72cwa.traesite.cn/` |
| 可见范围 | 仅自己可见（需要全员可访问时改站点访问策略后重新发布） |
| 首发 Deployment | `dep_6b039404a01c502e07fca3a4`（v1.0，成功） |
| 最新 Deployment | `dep_6b0398dff9d50cefa9d2cec4`（v1.2，成功） |
| 最后同步 | 2026-11-23 |
| 约束 | 网页版内容必须与模块文件一致，发版时同步更新并重新部署 |

---

## 5. 待决事项

1. **入口是否切换**：当前实际生效的入口仍是根目录 `AGENTS.md` 与 `hardware/prompts/`。若要改为以 `hardware/rules/` 为唯一入口，需提规则候选并获用户确认（见 C-20261123-02）。
2. **快照策略**：v1.0 起采用"整库快照"，后续如库变大可改为"按模块快照"。
