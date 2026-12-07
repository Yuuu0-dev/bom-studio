# 规则模块登记表

> 本文件是规则库的**权威索引**：有哪些模块、各自版本、依赖关系、版本历史。
> 每次发版必须先更新本文件，再更新 `versions/vX.Y/` 快照。

**库版本：v1.23 ｜ 最近更新：2026-11-26（Codex 白名单增量同步）**

---

## 1. 模块登记

### 1.1 Trae 侧（硬约束）

| 模块 ID | 文件 | 模块名 | 版本 | 依赖 | 一句话职责 |
|---|---|---|---|---|---|
| T00 | `trae/T00_入口与总原则.md` | 入口与总原则 | v1.1 | — | 五条总原则（含强制读规则、工具台前置）与全库地图 |
| T01 | `trae/T01_启动顺序.md` | 启动顺序 | v1.2 | T00 | 第 0 步强制读规则、第 0.5 步逻辑自检、第 6 步查工作台 |
| T02 | `trae/T02_工作区边界.md` | 工作区边界 | v1.0 | T00 | 只能在哪里读写、什么绝不能动 |
| T03 | `trae/T03_目录约定.md` | 目录约定 | v1.0 | T02 | 目录职责与四区工作流 |
| T04 | `trae/T04_迭代与确认.md` | 迭代与确认 | v1.2 | T00 | 半自动改规则、冲突裁决、更新历程与 log、减少来回审批的授权规则 |
| T05 | `trae/T05_上下文接力.md` | 上下文接力 | v1.0 | T03 T04 | 上下文超限时不压缩、快照 + 新目录 |
| T06 | `trae/T06_质量与命名.md` | 质量与命名 | v1.0 | T00 | 不编造、交叉核对、命名规范 |
| T07 | `trae/T07_增量扫描与同步.md` | 增量扫描与同步 | v1.0 | T00 T04 T06 | 只扫某个 AI 的变化、只改受影响模块 |
| T08 | `trae/T08_变更记录与清理.md` | 变更记录与清理 | v1.4 | T04 T06 | 变更账本、log 体积策略、清理脚本、稳定链接、分级缓存、接口鉴权与存储边界 |
| T09 | `trae/T09_工具工作台.md` | 工具工作台 | v1.0 | T04 T06 T08 | 工具登记、新旧判定、迭代与可优化点；对应 `hardware/workbox/` |
| T10 | `trae/T10_逻辑体检与纠正.md` | 逻辑体检与纠正 | v1.0 | T00 T04 T06 | 任务前思维漏洞自检；logic 账本四要素与更新规则 |
| T11 | `trae/T11_参考源登记.md` | 参考源登记 | v1.0 | T06 T10 | 外部参考按"问题 / 链接 / 用了哪条 / 是否解决"留证 |

### 1.2 WorkBuddy 侧（规则与用法）

| 模块 ID | 文件 | 模块名 | 版本 | 依赖 | 一句话职责 |
|---|---|---|---|---|---|
| W00 | `workbuddy/W00_概览与用法.md` | 概览与用法 | v1.0 | T00 | 这套库是什么、怎么用、怎么维护 |
| W01 | `workbuddy/W01_任务启动流程.md` | 任务启动流程 | v1.0 | T01 | 接到任务后的五步启动 |
| W02 | `workbuddy/W02_四区工作流.md` | 四区工作流 | v1.0 | T03 | 原始材料→草稿→底稿→交付的推进 |
| W03 | `workbuddy/W03_领域Prompt路由.md` | 领域 Prompt 路由 | v1.0 | W01 | 七个领域 prompt 怎么选、怎么加载 |
| W04 | `workbuddy/W04_复盘与规则候选.md` | 复盘与规则候选 | v1.0 | T04 | 复盘模板、候选编号、确认流程 |
| W05 | `workbuddy/W05_交付与命名.md` | 交付与命名 | v1.0 | T06 | 交付物结构、命名、未决事项 |
| W06 | `AGENTS.md` | 根规则与目录结构 | v1.3 | — | 强制读规则、启动顺序、边界、目录树、质量底线 |
| P-IDX | `../prompts/_索引.md` | 领域 Prompt 索引 | v1.0 | W03 | 8 个领域清单、加载规则、统一结构 |

### 1.3 Codex 侧（2026-11-23 扫描 `C:\Users\Administrator\.codex` 收录）

| 模块 ID | 名称 | 来源 | 版本 | 收录方式 |
|---|---|---|---|---|
| C00 | 规则来源总览 | `config.toml`、`rules/`、`skills/` | v1.0 | 摘要 |
| C01 | 执行策略白名单 | `rules/default.rules`（81 条，全 allow） | v1.1 | 统计摘要 + 本次增量（不复制命令串） |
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
| 2 | `Trae / rules` | `rules/trae/T00–T07`（8 篇） |
| 2 | `Trae / prompt` | `prompts/_索引.md` + `01–08`（9 篇，含维护类 08 增量同步） |
| 1 | `WorkBuddy` | `workbuddy/` |
| 2 | `WorkBuddy / rules` | `W01 任务启动流程`、`W02 四区工作流`、`W04 复盘与规则候选` |
| 2 | `WorkBuddy / prompt` | `W00 概览与用法`、`W03 领域 Prompt 路由`、`W05 交付与命名` |
| 1 | `Codex` | `C:\Users\Administrator\.codex`（rules / config.toml / skills） |
| 2 | `Codex / rules` | C00–C02（3 篇） |
| 2 | `Codex / prompt` | C10–C15（6 篇，原理图审查技能 + 内置技能清单） |
| 2 | `各 AI / log` | `rules/log/<ai>/` 过程记录（问题 / 思路架构 / 卡点 / 解法） |
| 2 | `各 AI / workbox` | 网页 workbox 栏目，镜像 `hardware/workbox/<ai>/` 工具条目 |
| 1 | `Gemini` | 骨架已建，本地未检测到 `.gemini`（G00 / G01 接入说明） |
| 1 | `Claude Code` | 骨架已建，本地未检测到 `.claude`（CL00 / CL01 接入说明） |
| 1 | `DeepSeek Harness` | 骨架已建，本地未检测到配置目录（D00 / D01 接入说明） |

**log（过程层）**：每个 AI 一个目录，格式见 `log/_log规范.md`；与更新历程、版本记录三者必须对得上，硬规则见 `trae/T04` 第 6 节。

**新增 AI 的接入方式**：建 `rules/<ai>/rules/` 与 `rules/<ai>/prompt/` 两个目录 → 各自写独立模块 → 在 1.1/1.2 表登记 → 在 `site/index.html` 的数据层 `LIBS` 增加同名对象（含 `history`）→ 生成快照并发版。网页无需改结构。

**更新历程**：每个 AI 分支在网页上有一个 `更新历程` 页（`#/<ai>/history`），按时间倒序记录版本、时间、**最初要解决的问题**、具体改动点与涉及模块。规则：每次改动追加一条，不改历史条目；条目内容应与本节版本记录、`复盘日志.md` 对得上。

---

### 1.7 FAQ 侧（桌面同步）

| 模块 ID | 文件 | 模块名 | 版本 | 依赖 | 一句话职责 |
|---|---|---|---|---|---|
| F00 | `faq/rules/RULES_GLOBAL.md` | 全局规则 | v1.2.0 | — | 交互原则、质量标准、风险 L0/L1/L2、可行性权重、优先级、闭环协作 |
| F01 | `faq/rules/rules.md` | Rules 入口 | v1.0 | F00 | 唯一维护文件与加载顺序 |
| F02 | `faq/rules/CAPABILITY_BOUNDARIES.md` | 能力边界 | v1.0 | F00 | 何时直接做、何时核验或引入辅助 |
| F03 | `faq/rules/PROBLEM_LOG.md` | 问题日志 | v1.0 | F00 | 可复用问题、根因、方案、验证与迭代 |
| F04 | `faq/rules/TASK_STATE.md` | 任务状态 | v1.0 | F00 | 复杂任务检查点、暂停恢复与交接 |
| F05 | `faq/rules/ITERATION_LOG.md` | 迭代记录 | v1.2.0 | F00 | 规则与 Prompt 的修改留痕与回滚点 |
| FP00–FP09 | `faq/prompt/*.md` | 场景 Prompt | v1.0 | F00 | 场景说明 + 8 个场景 + 模板 |

- 来源：`E:\Users\Administrator\Desktop\FAQ`（原件只读，未改动）
- 同步方式：整目录镜像到 `hardware/rules/faq/`，网页新增 `FAQ 规则集` 分支

## 2. 版本记录

| 库版本 | 日期 | 变更摘要 | 涉及模块 | 来源候选 | 快照目录 |
|---|---|---|---|---|---|
| v1.0 | 2026-11-23 | 首次把规则拆分为 Trae 侧 7 个模块 + WorkBuddy 侧 6 个模块，建立登记表、快照与网页版 | 全部（T00–T06、W00–W05） | 用户直接指令 | `versions/v1.0/` |
| v1.1 | 2026-11-23 | 网页重构为三层文件夹式结构（AI → rules/prompt → 内容），新增 Codex 预留位、居中阅读版式与图片处理；模块内容随层级重新编组 | 全部（内容未改写，按层级重新归组） | 用户直接指令 | `versions/v1.1/` |
| v1.2 | 2026-11-23 | 扫描 Codex 根目录并接入网页：新增 C00–C02（规则）、C10–C15（技能提示词）；登记表新增 1.3 节 | C00–C15 | 用户直接指令 | `versions/v1.2/` |
| v1.3 | 2026-11-23 | 新增 T07 增量扫描与同步（规则）与 `prompts/08_AI增量同步.md`（维护类提示词），支撑单 AI 增量扫描与只更新变化部分 | T07、08 | 用户直接指令 | `versions/v1.3/` |
| v1.4 | 2026-11-23 | 每个 AI 分支新增"更新历程"页：版本、时间、具体改动点、涉及模块；首页增加"最近更新"区块 | 网页层（site） | 用户直接指令 | `versions/v1.4/` |
| v1.5 | 2026-11-23 | 更新历程与 log 升为硬规则（T04 v1.1）；新增每 AI log 目录与首条记录；更新历程增加"要解决的问题"；新增 Gemini / Claude Code / DeepSeek Harness 分支骨架 | T04、log、G/CL/D 分支 | 用户直接指令 | `versions/v1.5/` |
| v1.6 | 2026-11-23 | 新增 T08：文件级变更账本 `_changes.jsonl`、log 体积与归档阈值、本地清理脚本；三个 AI 的 log 增加 `_index.md` | T08、_changes.jsonl、log | 用户直接指令 | `versions/v1.6/` |
| v1.7 | 2026-11-23 | 固定链接 + 缓存自愈：新增 `site/version.json` 与 `APP_VER` 比对，自动带时间戳重载；T08 增加第 4 节硬规则 | T08、site | 用户直接指令 | `versions/v1.7/` |
| v1.8 | 2026-11-23 | 修复私有站点下版本探测失效：根节点新增 `data-build`，`version.json` 不可用时改为重取页面比对，同一会话锁防重复刷新 | T08、site | 用户直接指令 | `versions/v1.8/` |
| v1.9 | 2026-11-23 | 新增 T09 工具工作台与 `hardware/workbox/`（总索引 + 规范 + 六 AI 子目录，登记 2 个工具）；T00/T01/AGENTS.md 写死"任务前强制读全局规则" | T09、T00、T01、workbox | 用户直接指令 | `versions/v1.9/` |
| v1.10 | 2026-11-23 | 补登记：WB-T002 工具条目与索引版本同步到实际状态（v1.9） | workbox | 用户直接指令 | `versions/v1.10/` |
| v1.11 | 2026-11-23 | 新增 T10 逻辑体检与 `hardware/logic/`；T04 增第 8 节授权规则；T01 增第 0.5 步；清理脚本 v1.1 覆盖 logic 与工具日志；workbox 增 `_log.md` | T10、T04、T01、logic、WB-T001 | 用户直接指令 | `versions/v1.11/` |
| v1.12 | 2026-11-23 | 新增 T11 参考源登记；log 规范固定"参考源"字段；AGENTS.md 质量底线写入引用必须登记；新增 L02 回溯记录 | T11、log | 用户直接指令 | `versions/v1.12/` |
| v1.13 | 2026-11-23 | 同步桌面 FAQ 规则集：新增 `faq/` 镜像（6 篇规则 + 10 篇提示词）与网页 `FAQ 规则集` 分支 | F00–F05、FP00–FP09 | 用户直接指令 | `versions/v1.13/` |
| v1.14 | 2026-11-23 | 左侧目录默认收拢；点击条目不再自动展开父级；搜索命中临时展开、清空后恢复 | site | 用户直接指令 | `versions/v1.14/` |
| v1.15 | 2026-11-23 | 增量扫描 WorkBuddy / Codex：WorkBuddy 新增 W06 根规则与 P-IDX 领域 Prompt 索引；Codex 无变化 | W06、P-IDX | 用户直接指令 | `versions/v1.15/` |
| v1.16 | 2026-11-23 | Codex 二次扫描：`default.rules` 10:29 增至 81 条（+20，全 allow），C01 升 v1.1 并补增量说明 | C01 | 用户直接指令 | `versions/v1.16/` |
| v1.17 | 2026-11-23 | 手机端白屏修复：访问策略改 public（用户确认）；`matchAll` 改 exec 循环；T08 升 v1.3 写入公开策略与移动端兼容硬规则 | site、T08 | 用户确认 | `versions/v1.17/` |
| v1.18 | 2026-11-23 | 简化返回：文档页与更新历程加返回按钮，新增 rules/prompt/log/workbox 列表页，翻页条固定"返回列表" | site | 用户直接指令 | `versions/v1.18/` |
| v1.19 | 2026-11-23 | 简化下钻：首页卡片进入 AI 概览页（四文件夹卡片），列表页与文档页新增分组切换条 | site | 用户直接指令 | `versions/v1.19/` |
| v1.20 | 2026-11-23 | 前后端一起部署：新增 FunctionWeb 预览站（Node 20 服务 + /api/health、/api/meta、/api/version），前端加后端状态角标 | site、WB-T003 | 用户直接指令 | `versions/v1.20/` |
| v1.21 | 2026-11-24 | 双站分工：全栈站升为主站并含接口，静态站保留为副本（页面左下角提示并链接全栈版）；同源单文件，按域名决定是否显示副本提示 | site | 用户直接指令 | `versions/v1.21/` |
| v1.22 | 2026-11-24 | 后端缓存分级 + ETag；去掉重复的整页版本探针；新增 Token 鉴权的管理接口与内容存储（公开 /api/content、私有 /api/admin/content、导出 /api/admin/export）；T08 升 v1.4 写入接口与存储边界 | site、T08、WB-T003 | 用户直接指令 | 并入 `versions/v1.22.1/` |
| v1.22.1 | 2026-11-24 | 实测平台网关强制 no-store 且忽略 If-None-Match；后端角标改 sessionStorage 缓存 30 分钟，减少 /api/meta 调用 | site | 用户直接指令 | `versions/v1.22.1/` |
| v1.23 | 2026-11-26 | Codex 白名单 81→97 条（BOMExportWizard 打包与运行校验），C00/C01 更新；WorkBuddy 规则核对无变化 | site | 用户直接指令 | `versions/v1.23/` |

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
| 发布版本 | v1.23（Codex 白名单增量同步） |
| Site 名称 | Rules Library Fullstack（**主站**） / WorkBuddy Rules Library（静态副本） |
| Site ID | `37lfuq7cgx91ikzvd8n`（全栈主站） / `37lemfnuferyft72cwa`（静态副本） |
| 访问地址 | 主站 `https://37lfuq7cgx91ikzvd8n.traesite.cn/`<br>副本 `https://37lemfnuferyft72cwa.traesite.cn/` |
| 可见范围 | 两站均为公开（2026-11-23 经用户确认） |
| 首发 Deployment | `dep_6b039404a01c502e07fca3a4`（v1.0，成功） |
| 最新 Deployment | 主站 `dep_6b0792754f3207ab80c93750`（v1.23，成功）<br>副本 `dep_6b0792b1a81525b8bdee0a15`（v1.23，成功） |
| 后端接口 | `/api/health`（no-store）、`/api/meta`、`/api/version`、`/api/content`；管理接口 `/api/admin/status`、`/api/admin/content`、`/api/admin/export` 需令牌 |
| 令牌 | 由部署包内 `secret.json` 提供（不入 `public/`、不进 Git）；平台不接受非空 `runtime.environment`，故不用环境变量 |
| 最后同步 | 2026-11-26 |
| 约束 | 网页版内容必须与模块文件一致，发版时同步更新并重新部署 |

---

## 5. 待决事项

1. **入口是否切换**：当前实际生效的入口仍是根目录 `AGENTS.md` 与 `hardware/prompts/`。若要改为以 `hardware/rules/` 为唯一入口，需提规则候选并获用户确认（见 C-20261123-02）。
2. **快照策略**：v1.0 起采用"整库快照"，后续如库变大可改为"按模块快照"。
