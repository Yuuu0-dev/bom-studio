# 通用 BOM 清单整理工具 — 系统架构设计与任务分解（ARCH v1.0）

> 作者：高见远（Gao）· 架构师 ｜ 日期：2026-12-05 ｜ 状态：供工程师实现
> 依据：`PRD_v1.md`（R01–R15 / Q1–Q6）、`09_BOM整理工具.md`（样本事实与参考工具能力）、`prompts/02_硬件与BOM.md`（外部数据兼容性原则 / 跨源语义等价原则，硬约束）
> 配套：`class-diagram.mermaid`、`sequence-diagram.mermaid`（本文件内嵌同源图）

---

## 0. 架构输入与约束基线

### 0.1 必读输入（已逐条吸收）

| 来源 | 关键约束 |
|---|---|
| PRD_v1.md | 三步交互（拖入→整理→导出）；R01–R15 需求池；Q1–Q6 默认值不阻塞；`01_原始材料/003/` 只读 |
| 09_BOM整理工具.md | 单 sheet 含 A/B 面分段、表头第 3 行、签字行 R78–R80、区间/空序号替代料/合并单元格/中英文逗号混排；V41 `consolidate()` 与 `side_rank` 可借鉴；`supplier.py` 不启用 |
| 02_硬件与BOM.md | **字段身份由内容不变量决定，表头仅弱提示**；魔数识别真实格式；元信息行自动跳过；数字列（序号/编码/单价/坐标）负向排除；重复类差异只报一次；伪行过滤 |

### 0.2 环境事实（不可臆造）

- Python 3.13.14；已装 `openpyxl` / `xlrd` / `xlwt` / `PyInstaller`。
- **无 tkinter**（`find_spec` 为 False），GUI 不得依赖 tkinter。
- **已实测可 import**：`pywebview`、`eel`（主理人 2026-12-05 在 Python 3.13.14 验证通过）；两者均比 tkinter 可行，最终 GUI 选型见 §1.2（结论：pywebview）。
- 仍需 pip 安装：`pytest`（见 §6）；pywebview 的 Windows 端 `pythonnet` 随其安装自动带入，无需额外操作。
- 输出一律新建文件；**禁止写入** `01_原始材料/003/` 与任何只读原件。

### 0.3 架构总原则

1. **单一中间表示**：所有位号字段先经「区间展开器」变成 `RefDesSet`（集合）→ 去重 → 自然序 → 连续 ≥3 合并区间。R02/R03/R04/R08/R09 全部复用同一引擎，杜绝口径分裂。
2. **只增不改**：Reader 只读，Writer 只写新文件；`source_path != output_path` 作为硬断言。
3. **强校验 + 可选公式双路兜底**（Q1）：工具内校验为权威路径；Excel 公式为增强/变更哨兵路径（见 §4.3）。
4. **确定性可复现**：排序键固定 `(prefix.upper(), number)`；输出不依赖字典插入顺序；日志只记计数与错误码，不记物料明细。

---

## Part A — 系统设计

### 1. 实现方案与框架选型

#### 1.1 核心技术难点

| 难点 | 说明 | 对策 |
|---|---|---|
| D1 列语义无稳定表头 | AD 各版本列名中英混排、列序不同、表头在第 3 行 | `ColumnInferencer` 按内容不变量打分，表头别名权重 ≤0.2，负向排除序号/编码/单价/坐标 |
| D2 位号区间可逆解析 | `C41-C45` / `C9,C30,C41-C45` / 中文逗号 / 全角空格 | 统一 `RefDesSet` 中间表示，解析→集合→去重→自然序→区间分组 |
| D3 合并单元格与分段行 | 表头/签字行/物料行多处合并；A/B 面同表 | `MergedResolver` 填充合并值并标记 TITLE/SIGNATURE；`SideSegmenter` 三级优先 |
| D4 替代料空行跟随 | 空序号+空代号+有编码，紧跟主供 | `AltLinker` 状态机，只认"空序号且空代号且编码非空"，避免与签字行混淆 |
| D5 函数约束在无 regex 的 Excel 中实现 | 无法在 Excel 内正则展开区间 | 工具内强校验（权威）+ 输出副本公式/校验列/数据验证/变更哨兵（增强），见 §4.3 |
| D6 零 tkinter 的 GUI + 单文件 exe | 需简单 UI、强兼容、免安装 | **选定 pywebview**（已实测可 import）+ CLI/.bat 兜底，见 §1.2 |

#### 1.2 GUI 选型（最终结论：pywebview）

> **已验证事实**（主理人 2026-12-05，Python 3.13.14）：`pywebview` 与 `eel` 均可成功 `import`，tkinter 确实缺失。二者均可行，以下给出对比与**唯一最终选择**。

**最终选择：`pywebview`（HTML/CSS/JS 前端 + 系统 WebView2 渲染 + `拖入整理.bat`/CLI 兜底）。**

| 方案 | 依赖 / 运行机制 | 单文件 exe 可行性 | 兼容性 | UX 贴合 PRD | 结论 |
|---|---|---|---|---|---|
| **A. pywebview** | `pywebview` + 系统 WebView2/Edge（Win 自动带 `pythonnet`）；原生窗口内渲染本地 HTML，**无需自启 HTTP 服务** | ✅ PyInstaller onefile 成熟方案；`add-data` 打 web 资源 + `hiddenimports` 补 pythonnet；体积约 15–30MB | Win10/11 普遍自带 WebView2 Runtime；缺失时可 bootstrap；最坏有 CLI 兜底 | 原生窗口 + 拖拽 + 表格预览 + 状态栏，最贴合 PRD 草稿 | **✅ 最终采用** |
| C. Eel | `eel` + 本地 HTTP 服务 + 系统默认浏览器 `--app` 模式 | ✅ 可打包，但需处理本地端口/浏览器进程生命周期 | 依赖已装 Chrome/Edge；浏览器版本差异致 UI 不一致；需管理后台服务进程 | 近似 A，但浏览器外壳、地址栏/IP 端口暴露感强 | ❌ 备选（不选） |
| B. 本地 HTML + `http.server` | 仅 stdlib，手动起服务 + 浏览器 | ✅ | 最好 | 浏览器标签、需手动开服务、拖拽路径受限 | ❌ 不选 |
| D. 纯 CLI + 拖拽 .bat | 零 GUI 依赖 | ✅ | 最强 | 无表格预览 | ✅ **兜底必留**（与 A 并存） |
| E. PyQt/PySide | 大体积 Qt | ✅ 但 exe >80MB | 好 | 好但过重 | ❌ 不选（违"轻量少依赖"） |

**为什么定 pywebview 而非 eel（两者都已验证可用）**：
1. **UX 更贴合**：PRD UI 草稿是"原生窗口 + 表格预览 + 状态栏"，pywebview 直接创建原生窗口渲染 HTML，无浏览器地址栏/标签/IP 端口观感；eel 需经本地 HTTP + 浏览器 `--app`，外壳与版本差异不可控。
2. **交互更干净**：pywebview 的 `webview.open_file_dialog` 提供原生选文件、JS↔Python 桥直接调用 `BomStudioService`；eel 需暴露 `@eel.expose` 端点并维护后台 HTTP 服务进程与浏览器生命周期。
3. **打包更可控**：pywebview onefile 是成熟做法，依赖面收敛（web 资源 + pythonnet hiddenimports）；eel 还需在打包后处理服务端口占用与浏览器唤起时序。
4. **部署面相当**：两者都依赖系统组件（pywebview→WebView2，eel→Chrome/Edge），Win10/11 上 WebView2 覆盖率极高；且无论哪种，CLI/.bat 通道都是最终兜底，故 GUI 组件缺失不阻塞交付。

**单文件 exe 打包可行性（pywebview）**：
- `main.py --cli` 路径完全不经 WebView，可先独立验证核心逻辑；GUI 路径由 `webview.create_window(..., js_api=JsApi())` + `webview.start()` 启动。
- `build.spec`：`onefile=True`；`add-data` 打入 `app/ui/web/*`；`hiddenimports=["clr","Python.Runtime","openpyxl","xlrd","xlwt"]`；`excludes` 剔除 pytest/测试。
- WebView2 Runtime：Win11 内置、Win10 多数已装；若缺失，pywebview 提供 bootstrap 安装引导；即便渲染失败，用户仍可用 `拖入整理.bat` 完成全流程——**因此打包与交付不被系统组件阻挡**。
- 交付物：`BOMStudio_v1.0.0_win64.exe`（GUI 默认入口）+ 同一 exe 的 `--cli` 模式（.bat 调用），一份产物两条通道。

交互落地说明（诚实边界）：
- "选择文件"走 `webview.open_file_dialog`（原生对话框，最可靠）；
- HTML5 拖拽通过 pywebview JS↔Python 桥接解析释放的文件路径；若某版本桥接受限，拖拽自动降级为提示使用"选择文件"或 .bat，不阻塞主流程。

#### 1.3 单文件 exe 交付方案

- `main.py` 为唯一入口：无参数→启动 WebView；`--cli FILE [--out DIR] [--no-formula]`→CLI 模式；`--version`→版本信息。
- PyInstaller `build.spec`：`onefile=True`，`console=False`（CLI 用单独入口或检测参数），`add-data` 打入 `app/ui/web/*`，`hiddenimports` 含 `pythonnet` 相关（`clr`, `Python.Runtime`）、`openpyxl`、`xlrd`；排除测试与无关后端。
- `scripts/一键打包.bat` 调用 `pyinstaller build.spec --clean`，产物 `BOMStudio_v1.0.0_win64.exe` 写入 `releases/` 并生成 `release_manifest.json`（见 §8.4）。
- CLI 与 GUI 共用同一 `BomStudioService`，行为一致，避免双实现漂移。

#### 1.4 架构模式

分层 + 流水线（Pipeline）：
- **UI 层**：`app/ui`（WebView 与 JsApi）、`app/cli.py`。
- **应用服务层**：`app/core/pipeline.py::BomStudioService` 串联各步骤，持有 `ProcessOptions`，回传进度。
- **领域核心层**：`refdes` / `column_inferencer` / `side_segmenter` / `alt_linker` / `renumber` / `constraints`。
- **基础设施层**：`models` / `errors` / `config` / `logging_conf` / `version` / `export/bom_writer`。
- 依赖方向单向向内；核心层不感知 UI，便于单测。

---

### 2. 文件列表（相对 `bom_studio/`）

```
bom_studio/
├── ARCH_v1.md                      本文件
├── class-diagram.mermaid           类图（同源导出）
├── sequence-diagram.mermaid        时序图（同源导出）
├── PRD_v1.md                       上游 PRD
├── README.md                       快速开始 / 交互说明
├── requirements.txt                运行+构建依赖
├── .gitignore                      忽略 releases/*.exe、logs/、__pycache__/
├── main.py                         唯一入口（GUI/CLI 分发）
├── build.spec                      PyInstaller 单文件配置
├── app/
│   ├── __init__.py
│   ├── version.py                  版本号单一真相源
│   ├── config.py                   常量/阈值/开关默认值
│   ├── errors.py                   ErrorCode / AppError / 中文文案
│   ├── logging_conf.py             日志配置（不记物料明细）
│   ├── models.py                   数据类：RefDes/RefDesSet/ColumnMap/BomRow/...
│   ├── core/
│   │   ├── __init__.py
│   │   ├── format_detector.py      魔数识别 OLE2/ZIP
│   │   ├── sheet_reader.py         xlsx(xl,openpyxl)/xls(xlrd) 读取
│   │   ├── merged_resolver.py      合并单元格填充 + TITLE/SIGNATURE 标记
│   │   ├── column_inferencer.py    L04 内容特征列推断
│   │   ├── refdes.py               区间展开器/自然序/区间分组
│   │   ├── side_segmenter.py       A/B 面分段 + 冲突消解
│   │   ├── alt_linker.py           替代料一供→二供关联
│   │   ├── renumber.py             序号重排 + 用量重算
│   │   ├── constraints.py          ConstraintEngine：强校验 + 公式规格
│   │   └── pipeline.py             BomStudioService 编排
│   ├── export/
│   │   ├── __init__.py
│   │   └── bom_writer.py           静态写出 + 公式增强写出
│   ├── ui/
│   │   ├── __init__.py
│   │   ├── webview_app.py          pywebview 窗口与生命周期
│   │   ├── api.py                  JsApi：pick_file/process/export/version
│   │   └── web/
│   │       ├── index.html          页面结构（拖拽区/选项/预览/状态）
│   │       ├── style.css           样式
│   │       └── app.js              JS 交互与桥接调用
│   └── cli.py                      argparse CLI（.bat 拖入目标）
├── scripts/
│   ├── 拖入整理.bat                拖文件到此即整理导出（兜底通道）
│   └── 一键打包.bat                调用 PyInstaller 生成 exe
├── tests/
│   ├── conftest.py
│   ├── test_refdes.py              区间展开/自然序/幂等/中英文逗号
│   ├── test_column_inferencer.py   四类构造用例（中英命名/文本数字/全角/干扰列）
│   ├── test_side_segmenter.py      标题/备注/PCB 三级与冲突
│   ├── test_alt_linker.py          空行跟随/签字行排除
│   ├── test_pipeline.py            端到端（只读样本文本特征构造）
│   └── fixtures/                   构造用例文件（不含真实清单数据）
├── docs/
│   ├── CHANGELOG.md                语义化变更日志
│   ├── RELEASE_PROCESS.md          本地+GitHub Release 发布流程
│   └── USER_GUIDE.md               用户使用说明（含公式增强版说明）
└── releases/
    └── .gitkeep                    产物目录（exe/manifest 生成后入库到 Release）
```

---

### 3. 数据结构与核心接口

#### 3.1 类图

```mermaid
classDiagram
    direction LR

    class ErrorCode {
        <<enumeration>>
        E0001_FILE_NOT_FOUND
        E0002_UNSUPPORTED_FORMAT
        E0003_FILE_CORRUPTED
        E1001_EMPTY_SHEET
        E2001_COLUMN_INFER_LOW
        E2002_AMBIGUOUS_COLUMN
        E3001_REFDES_PARSE_ERROR
        E3002_REFDES_RANGE_INVALID
        E5001_EXPORT_WRITE_FAILED
        E5002_OUTPUT_PATH_INVALID
        W9001_QTY_MISMATCH
        W9002_SIDE_CONFLICT
        W9003_ALT_LINK_UNCERTAIN
        W9004_SIGNATURE_SKIPPED
    }

    class Side { <<enumeration>> A B UNKNOWN }
    class RowType { <<enumeration>> MAIN ALT TITLE SIGNATURE META }
    class ColumnRole {
        <<enumeration>>
        SEQ REF_DES CODE QTY UNIT NAME SPEC NOTE SIDE_HINT EXTRA
    }

    class RefDes {
        +str prefix
        +int number
        +natural_key() tuple
        +__str__() str
    }
    class RefDesSet {
        +list refs
        +from_text(text: str) RefDesSet
        +add(refdes) void
        +count() int
        +natural_sorted() list
        +to_ranges(threshold: int) str
        +canonical_expanded() str
    }
    class AltMaterial {
        +str code
        +str name
        +str spec
        +int order
    }
    class BomRow {
        +int source_index
        +RowType row_type
        +Side side
        +int seq
        +RefDesSet refdes
        +str code
        +int qty
        +str unit
        +str name
        +str spec
        +str note
        +list alternatives
    }
    class ColumnMap {
        +dict index_by_role
        +dict confidence
        +list warnings
        +get(role) int
        +require(role) int
    }
    class Segment {
        +Side side
        +int start_row
        +int end_row
        +str source
    }
    class BomDocument {
        +str source_path
        +str format
        +ColumnMap column_map
        +list segments
        +list rows
        +dict meta
    }
    class ProcessOptions {
        +bool merge_ranges
        +bool english_comma
        +bool renumber
        +bool qty_recompute
        +bool side_split
        +bool alt_link
        +bool formula_enhanced
        +str output_dir
    }
    class ProcessResult {
        +BomDocument document
        +list warnings
        +dict stats
        +str output_path
        +bool ok
    }
    class AppError {
        +ErrorCode code
        +str message
        +dict detail
        +to_user_message() str
    }
    class RawSheet {
        +list values
        +list merged_ranges
        +list title_rows
        +list signature_rows
    }
    class FormatDetector { +detect(path: str) str }
    class SheetReader { +read(path: str, fmt: str) RawSheet }
    class MergedResolver { +resolve(raw: RawSheet) RawSheet }
    class ColumnInferencer { +infer(raw: RawSheet) ColumnMap }
    class SideSegmenter { +segment(raw: RawSheet, cmap: ColumnMap) list }
    class AltLinker { +link(rows: list, cmap: ColumnMap) void }
    class Renumberer {
        +renumber(doc: BomDocument) void
        +recompute_qty(doc: BomDocument) void
    }
    class ConstraintEngine {
        +validate(doc: BomDocument) list
        +formula_spec(doc: BomDocument) dict
    }
    class BomStudioService {
        +ProcessOptions options
        +process(path: str, progress: Callable) ProcessResult
        +export(result: ProcessResult, path: str) str
    }
    class BomWriter {
        +write_static(doc: BomDocument, path: str) str
        +write_formula_enhanced(doc: BomDocument, path: str) str
    }
    class JsApi {
        +pick_file() str
        +process(path: str) dict
        +export(path: str) str
        +version() str
    }
    class Cli { +main(argv: list) int }

    RefDesSet "1" *-- "many" RefDes
    BomRow "1" *-- "1" RefDesSet
    BomRow "1" *-- "many" AltMaterial
    BomDocument "1" *-- "many" BomRow
    BomDocument "1" *-- "1" ColumnMap
    BomDocument "1" *-- "many" Segment
    ProcessResult "1" *-- "1" BomDocument
    BomStudioService --> ProcessOptions : uses
    BomStudioService --> FormatDetector
    BomStudioService --> SheetReader
    BomStudioService --> MergedResolver
    BomStudioService --> ColumnInferencer
    BomStudioService --> SideSegmenter
    BomStudioService --> AltLinker
    BomStudioService --> Renumberer
    BomStudioService --> ConstraintEngine
    BomStudioService --> BomWriter
    BomWriter --> BomDocument
    JsApi --> BomStudioService
    Cli --> BomStudioService
    AppError --> ErrorCode
```

#### 3.2 核心接口（函数签名 / 入参 / 出参 / 错误码）

| 模块.函数 | 入参 | 出参 | 失败错误码 |
|---|---|---|---|
| `format_detector.detect` | `path:str` | `fmt:str`（`"xls"`/`"xlsx"`） | E0001/E0002/E0003 |
| `sheet_reader.read` | `path:str, fmt:str` | `RawSheet` | E0003/E1001 |
| `merged_resolver.resolve` | `raw:RawSheet` | `RawSheet`（值已填充，标记 title/signature） | — |
| `column_inferencer.infer` | `raw:RawSheet` | `ColumnMap`（含 confidence/warnings） | E2001/E2002 |
| `side_segmenter.segment` | `raw:RawSheet, cmap:ColumnMap` | `list[Segment]` + 每行 `side` | W9002 |
| `refdes.from_text` | `text:str` | `RefDesSet` | E3001/E3002 |
| `refdes.to_ranges` | `threshold:int=3` | `str`（英文逗号规范串） | — |
| `alt_linker.link` | `rows:list, cmap:ColumnMap` | 每行 `row_type`/`alternatives` | W9003 |
| `renumber.renumber` | `doc:BomDocument` | 主供行 `seq=1..N`（面序 A→B） | — |
| `constraints.validate` | `doc:BomDocument` | `list[warning]`，并返回已修正值 | W9001/W9004 |
| `constraints.formula_spec` | `doc:BomDocument` | `dict`（单元格→公式/校验规则） | — |
| `pipeline.process` | `path:str, options:ProcessOptions, progress` | `ProcessResult` | 聚合任一 |
| `bom_writer.write_formula_enhanced` | `doc:BomDocument, path:str` | `str`（新文件路径） | E5001/E5002 |
| `api.process` / `api.export` | `path:str` / `result,dir` | `dict` / `str` | 透传 AppError |

**关键行为约定**
- `refdes.from_text`：接受 `-`、`,`、`，`（U+FF0C）、`，`（U+3001）、全角空格 U+3000、半角空格；正则 `([A-Za-z]+)(\d+)` 抓取前缀+数字；区间 `X-Y` 要求同前缀且 Y≥X，否则 E3002。
- `to_ranges(3)`：自然序后连续且同前缀、数字连续、长度 ≥3 → `首-尾`；长度 ==2 → 逗号列举（样本 `R73,R74`）；非连续用英文逗号 `,`（U+002C）。
- `count()`：`RefDesSet` 去重后元素数；替代行/空白代号为 0。
- `column_inferencer`：每列算 5 类特征分（refdes/qty/seq/code/text），阈值 0.6；表头别名加权 ≤0.2；序号/编码/单价/坐标列对 qty 做负向排除（硬性降权）。

#### 3.3 错误码表

| 码 | 含义 | 用户文案（zh-CN） |
|---|---|---|
| E0001 | 文件不存在/不可读 | 找不到该文件，请重新拖入 |
| E0002 | 魔数不支持 | 不是有效的 xls/xlsx 文件（按内容识别） |
| E0003 | 文件损坏/读取异常 | 文件读取失败，可能已损坏 |
| E1001 | 无有效工作表/空表 | 工作表为空或无数据 |
| E2001 | 列推断置信度不足 | 无法可靠识别列，请检查是否为标准材料清单 |
| E2002 | 列角色冲突 | 有多列疑似同一字段，请人工确认 |
| E3001 | 位号解析失败 | 代号含无法识别的字符 |
| E3002 | 区间非法（如 C45-C41） | 位号区间起止不合法 |
| E5001 | 写出失败 | 导出失败，请检查文件是否被占用 |
| E5002 | 输出路径无效 | 输出目录不可写 |
| W9001 | 用量与位号数不符（已按位号数修正） | 提示+记录，不阻断 |
| W9002 | 面别冲突（标题行 vs 备注列） | 提示人工复核 |
| W9003 | 替代料归属不确定 | 提示人工复核 |
| W9004 | 跳过签字/伪行 | 状态栏计数 |

---

### 4. 程序调用流程

#### 4.1 总体时序图

```mermaid
sequenceDiagram
    autonumber
    actor U as 用户
    participant W as WebView UI (index.html/app.js)
    participant A as JsApi (api.py)
    participant S as BomStudioService (pipeline.py)
    participant F as FormatDetector
    participant R as SheetReader
    participant M as MergedResolver
    participant C as ColumnInferencer
    participant SG as SideSegmenter
    participant RD as RefDesSet (refdes.py)
    participant AL as AltLinker
    participant RN as Renumberer
    participant CE as ConstraintEngine
    participant BW as BomWriter

    U->>W: 拖入/选择 xls|xlsx 文件
    W->>A: pick_file() 或 drop(file)
    A-->>W: 文件路径 path
    U->>W: 点击「开始整理」
    W->>A: process(path, options)
    A->>S: process(path, options, progress)
    S->>F: detect(path)
    F-->>S: fmt(OLE2/ZIP) 或 E0002
    S->>R: read(path, fmt)
    R-->>S: RawSheet(values, merged_ranges)
    S->>M: resolve(raw)
    M-->>S: RawSheet(合并值填充, title/signature 标记)
    S->>C: infer(raw)
    C-->>S: ColumnMap(confidence) 或 E2001
    S->>SG: segment(raw, cmap)
    SG-->>S: segments(A/B/UNKNOWN), 排除签字行, W9002
    loop 每个物料行的代号字段
        S->>RD: from_text(text).to_ranges(3)
        RD-->>S: 规范串 + count
    end
    S->>AL: link(rows, cmap)
    AL-->>S: 主供/替代关联(一供→二供), W9003
    S->>RN: renumber(doc) + recompute_qty(doc)
    RN-->>S: seq 1..N, qty=count
    S->>CE: validate(doc)
    CE-->>S: warnings(W9001/W9004) + 已修正
    S-->>A: ProcessResult(document, warnings, stats)
    A-->>W: 预览表格 + 状态/警告
    U->>W: 点击「导出 xlsx」
    W->>A: export(result, output_dir)
    A->>S: export(result, path)
    S->>BW: write_formula_enhanced(doc, out) 或 write_static
    BW-->>S: 新文件路径(硬断言 source != out)
    S-->>A: output_path
    A-->>W: 显示保存路径 + 校验列说明
    W-->>U: 完成
```

#### 4.2 区间展开器子流程（R02/R03/R04/R08/R09 共用）

```mermaid
flowchart TD
    A[代号文本<br/>C9,C30,C41-C45] --> B[全角/中文逗号/空格 → 英文逗号与空格]
    B --> C[按 , 与 - 切分 token]
    C --> D{token 含 - ?}
    D -- 是 --> E[解析两端 X-Y<br/>同前缀且 Y≥X?]
    E -- 否 --> ERR[E3002 区间非法]
    E -- 是 --> F[展开 X..Y 逐个 RefDes]
    D -- 否 --> G[解析单号 prefix+number]
    F --> H[RefDesSet 去重]
    G --> H
    H --> I[自然序 key=(prefix.upper, number)]
    I --> J[连续段长度≥3 → 首-尾]
    J --> K[长度2 → 逗号列举;其余用英文逗号]
    K --> L[输出规范串 + count]
```

#### 4.3 关键子流程与规则（重点）

**A. 正反面识别优先级与冲突消解（R10 / Q2）**

三级信号，逐行计算 `side`：

1. **标题行（段级、最高优先）**：扫描含 `（A面）`/`(A面)`/`A面`/`B面`/`Top Side`/`Bottom Side` 的行，标记 `TITLE`；从某标题行到下一个标题行之间的物料行继承该 `context_side`。标题行本身不入物料统计。样本 R1→A、R81→B。
2. **备注列（行级、辅助）**：若该行备注含 `B面`/`A面`，给出 `note_side`。
   - 冲突规则：若 `context_side` 存在且与 `note_side` 不同 → **标题行优先**（取 `context_side`），发 W9002 并记录两者到日志；整段备注与标题矛盾时同样按标题，但 W9002 升级提示人工复核。样本中备注 `B面` 与 R81 标题一致，无冲突。
   - 无 `context_side` 时，取 `note_side`。
3. **PCB 层兜底（最低）**：仍未知时，看规格/名称是否含 `四层板`/`多层板`/`Top`/`Bottom`/`顶层`/`底层` 或存在"线路板"行（样本 R99 四层板）→ 判为多层板但行侧别保持 `UNKNOWN`，归入单一段并标注"未分面"；**单面板不强行分面**。

**签字行/伪行排除**：满足任一即 `SIGNATURE` 或 `META`，不计物料、不占序号：
- 序号+代号均空，且名称/备注含 `编制|审核|批准|更改|日期|签名|签字`；或样本 R78–R80 这类行；
- 整行空；页脚/标题类 `XT-xxx VERx.x` 用位号形态校验剔除（跨源原则）。
- **与替代料区分**：替代行虽空序号+空代号，但"子件编码"非空且无签字关键词 → 判 `ALT`，不得误删（W9004 只针对签字行）。

**B. 序号重排覆盖"中间或两头增删减改"（R07）**

序号与用量是**派生字段**，永不信任输入值；每次 `process()` 做确定性全量重算：

| 变更场景 | 处理路径 |
|---|---|
| 源头文件中/头/尾增删改行 | 重新拖入 → `process()` 从零解析 → 主供行按面序 A→B、面内保持源行序 → `seq=1..N`，跳号/重复自然消失 |
| 输出副本在 Excel 中插/删行 | 公式增强版 `序号列` 用 `COUNTIF` 动态公式自动重排（见下表），无需重跑 |
| 输出副本改了代号导致数量变化 | 变更哨兵列置"⚠已修改"→ 提示重新整理；重拖输出文件（本身是合法 xlsx）即可全量重算 |

重载策略：`BomStudioService` 无状态，输入即真相；`解析→分段→关联→重排→校验` 每步纯函数式，输出仅依赖当前输入，故增删改天然幂等。

**C. 函数约束双路兜底（R08/R09 / Q1 具体落地）**

> 事实：Excel 无内置正则，纯公式无法可靠展开 `C41-C45`。故采用双路，且明确各自边界。

**路径一（工具内强校验，v1.0 默认、权威）** — 发生在流水线 `renumber` 与 `constraints.validate` 步：
- 每个主供行：`qty := refdes.count()`（R09），写静态值；
- 比对源用量，不一致发 W9001 并按 R09 修正；
- 校验 `seq` 连续与替代行不占号；
- 忽略单元格格式差异：读入时统一 `str(value).strip()` 后解析，格式/空格/符号不进入计数。

**路径二（输出副本公式增强，可关闭；发生在 `BomWriter.write_formula_enhanced` 导出步）** — 写在新文件的**数据行**（从第 `first_row` 行，样本为第 4 行，表头在第 3 行）：

| 列 | 名称 | 单元格内容（r = 数据行号） | 作用 |
|---|---|---|---|
| B | 序号 | `=IF(TRIM(C{r})="","",COUNTIF($C${first}:C{r},"<>"))` | 代号非空才给号；插删行自动重排；替代行(空代号)自动跳过 |
| I | 基本用量 | 静态权威值（路径一结果）；可选绑定模式 `=L{r}` | 默认静态保证兼容；绑定模式随校验值变 |
| J | 位号数-令牌 | `=IF(TRIM(C{r})="",0,LEN(TRIM(C{r}))-LEN(SUBSTITUTE(SUBSTITUTE(SUBSTITUTE(SUBSTITUTE(TRIM(C{r}),",",""),"，","")," ",""),"　",""))+1)` | 逗号/空格分隔 token 数（区间计 1） |
| K | 区间补偿 | 静态数：`工具内count - J公式值`（如 `C9,C30,C41-C45`：3→7，补偿 4）；替代行 0 | 校准令牌数到真实位号数 |
| L | 位号数(校验值) | `=J{r}+K{r}` | 期望用量 |
| M | 用量校验 | `=IF(I{r}=L{r},"OK","⚠不符")` | 不一致告警；条件格式：非 OK 红底 |
| N | 变更哨兵 | `=IF(EXACT(C{r},O{r}),"未修改","⚠已修改-请重新整理")` | 代号任何文本改动即触发（覆盖"改区间但 token 数不变"的漏检） |
| O | 代号原值(隐藏列) | 导出时的代号静态文本 | 供 N 比较 |

附加约束：
- **数据验证** 在 I 列：整数 ≥0；主供行提示"应等于位号数(校验值)"。
- **条件格式** 在 M、N 列：`⚠` 开头 → 红底黄字。
- 列 J/K/L/M/N/O 在 `options.formula_enhanced=False` 时不写，只输出标准 9 列（面别/序号/代号/子件编码/基本用量/计量单位/子件名称/子件规格/备注）。
- 诚实边界：改了代号后 K 的静态补偿不随区间端点变化，故 L 仅作"变更检测"而非"Excel 内重新展开"；真正重算必须重跑工具。这正是"双路兜底"的含义——工具保证正确，公式保证"改了能发现"。

**D. 合并单元格处理（R06）**
- 读：遍历 `merged_cells.ranges`，将区域内每格填为左上角值（避免空列错列）；同时依据表头/签字关键词标记 TITLE/SIGNATURE。
- 写：输出为新建 xlsx，不复制合并区域，统一写平铺值（可配置保留表头合并），从根本上避免合并导致的错位。

---

### 5. 待明确事项（Q1–Q6 已给默认，不阻塞）

| # | 事项 | 采用默认 | 影响 |
|---|---|---|---|
| Q1 | 函数约束含义 | 工具内强校验 + 输出副本可选公式（双路） | §4.3C |
| Q2 | 正反面口径 | 标题行→备注→PCB 层兜底；签字行排除 | §4.3A |
| Q3 | 替代料规则 | v1.0 仅"空序号+空代号+有编码"跟随主供；一供→二供 | §4.3A |
| Q4 | 输出命名 | `<原文件名去空格>_整理_v1.xlsx`，默认输出到桌面/用户指定目录 | `config.py` |
| Q5 | 双端认证前置 | 先交付本地 exe；`gh auth login` 与飞书授权由用户提供后归档 | §8.4 |
| Q6 | 区间阈值 | 连续 ≥3 合并；2 个用英文逗号 | `config.MERGE_THRESHOLD=3` |

补充假设（如需变更走 v1.1）：v1.0 仅输出 xlsx（xls 输出延后）；不启用联网选型；不读 AD 原生工程；不做插件/贴片后置（R15 为 v1.1）。

---

## Part B — 任务分解

### 6. 依赖包清单

```txt
# requirements.txt
openpyxl>=3.1.2        # xlsx 读写（已装）
xlrd>=2.0.1            # xls 读取（已装）
xlwt>=1.3.0            # xls 写出备用（已装）
pywebview>=5.0         # GUI 最终选型（已装并实测 import 成功；Windows 端 pythonnet 随其带入）
PyInstaller>=6.0       # 单文件 exe 打包（已装）
pytest>=8.0            # 单元测试（需新装）
```
> 备选已验证：`eel` 也可 import 成功，但按 §1.2 结论不选（运行机制/UX/打包均不如 pywebview）。`eel` 不作为运行依赖，保留为应急备选，不写入 requirements。

安装命令：
```bash
pip install -r requirements.txt
# 或逐条（已装的会跳过，当前仅 pytest 真正需要新装）：
pip install "openpyxl>=3.1.2" "xlrd>=2.0.1" "xlwt>=1.3.0" "pywebview>=5.0" "pyinstaller>=6.0" "pytest>=8.0"
```
> 注意：`pywebview` 在 Windows 依赖 `pythonnet`/`clr`，本地环境已安装验证通过；打包时需在 `build.spec` 的 `hiddenimports` 显式声明。GUI 组件（WebView2）不可用时 `cli.py`/`.bat` 不依赖 pywebview，可独立运行，交付不阻塞。

### 7. 任务列表（按实现顺序，依赖明确）

| ID | 任务名 | 源文件（≥3） | 依赖 | 优先级 |
|---|---|---|---|---|
| **T01** | **项目基础设施**（配置+入口+依赖+打包骨架） | `requirements.txt`, `main.py`, `app/version.py`, `app/config.py`, `app/errors.py`, `app/logging_conf.py`, `build.spec`, `scripts/一键打包.bat`, `.gitignore`, `README.md` | — | P0 |
| **T02** | 数据模型与只读解析层 | `app/models.py`, `app/core/format_detector.py`, `app/core/sheet_reader.py`, `app/core/merged_resolver.py`, `app/core/column_inferencer.py`, `tests/test_column_inferencer.py` | T01 | P0 |
| **T03** | 位号引擎与语义处理（核心） | `app/core/refdes.py`, `app/core/side_segmenter.py`, `app/core/alt_linker.py`, `app/core/renumber.py`, `app/core/constraints.py`, `tests/test_refdes.py`, `tests/test_side_segmenter.py`, `tests/test_alt_linker.py` | T02 | P0 |
| **T04** | 服务编排、导出与 UI/CLI 集成 | `app/core/pipeline.py`, `app/export/bom_writer.py`, `app/ui/webview_app.py`, `app/ui/api.py`, `app/ui/web/index.html`, `app/ui/web/style.css`, `app/ui/web/app.js`, `app/cli.py`, `scripts/拖入整理.bat` | T02, T03 | P0 |
| **T05** | 测试回归、打包、版本与发布验收 | `tests/test_pipeline.py`, `tests/conftest.py`, `docs/CHANGELOG.md`, `docs/RELEASE_PROCESS.md`, `docs/USER_GUIDE.md`, `releases/.gitkeep`, `scripts/一键打包.bat`(完善) | T04 | P0/P1 |

任务要点：
- **T01** 定义 `ProcessOptions` 默认值、`ErrorCode` 与中文文案、`MERGE_THRESHOLD=3`、`version.py` 单一真相源；`main.py` 完成 `--cli/--version/GUI` 分发骨架；`build.spec` 预留 `add-data`/`hiddenimports`。
- **T02** 严格按 L04：魔数识别、元信息行跳过、合并单元格填充、列特征打分；`ColumnMap.require()` 缺关键列抛 E2001。
- **T03** 是系统心脏：`RefDesSet` 必须幂等；`side_segmenter` 实现三级优先与 W9002；`constraints.formula_spec()` 产出 §4.3C 的单元格→公式字典。
- **T04** `pipeline.process()` 串联全链路并回传进度；`bom_writer` 两种模式；UI 三主操作 + 选项默认开；CLI 与 GUI 共用 Service。
- **T05** 用四类构造用例（中英命名/文本数字/全角/干扰列）做回归（跨源原则第 5 条）；打包生成 exe + manifest；按 §8.4 发布。

### 8. 共享知识（跨文件约定）

**8.1 命名**
- 模块/函数/变量 `snake_case`；类 `PascalCase`；常量 `UPPER_SNAKE`；枚举成员大写。
- 代码内统一用 `refdes` 指代位号/代号；UI 文案用"代号/位号"；`side` 取值固定 `'A'`/`'B'`/`None(UNKNOWN)`。
- 错误一律 `raise AppError(code, message, detail)`，禁止裸 `Exception` 冒泡到 UI。

**8.2 编码与规范化**
- 全部源码 UTF-8；输出 xlsx 内部 UTF-8。
- 分隔符统一 U+002C `,`；读入兼容 U+FF0C`，`、U+3001`。、U+3000　、半角空格。
- 所有时间 ISO 8601（日志/ manifest / CHANGELOG）。

**8.3 异常与日志**
- UI 边界统一捕获 `AppError` → `to_user_message()` 显示；未预期异常记录 `exc_info` 并提示"内部错误，请查看日志"。
- 日志格式 `%(asctime)s | %(levelname)s | %(name)s | %(message)s`；文件 `logs/bomstudio.log`，1MB×3 轮转；**只记计数、码、路径，不记物料明细**（知识库约束）。
- 重复类差异只报一次（跨源原则第 5 条）：同一行的 QTY_MISMATCH 与 SIDE_CONFLICT 去重后各报一次。

**8.4 版本命名与可回溯记录（exe + 本地 + GitHub Release）**

- **版本命名规范**：`BOMStudio_v{MAJOR}.{MINOR}.{PATCH}[-rc{N}]_win64[{_yyyyMMdd}].exe`
  - 例：`BOMStudio_v1.0.0_win64.exe`、`BOMStudio_v1.1.0-rc1_win64_20260110.exe`。
  - `version.py` 定义 `VERSION="1.0.0"`、`__version__`、`BUILD_DATE`、`GIT_TAG`；CLI `--version` 与 UI「关于」读取同一源。
- **本地版本记录**：`docs/CHANGELOG.md` 按 Keep-a-Changelog 记 Added/Changed/Fixed；每次打包产出 `releases/release_manifest.json`：`{version, file, sha256, size_bytes, build_time_iso, python, commit, notes}`。
- **GitHub Release 对应**：tag `v1.0.0` → Release 上传 exe + manifest + CHANGELOG 摘录；Release Notes 模板含"变更点/验收清单/样本核对结果/sha256"。
- **飞书同步**：`09_BOM整理工具.md` 版本表追加行，记录 `版本号 | 日期 | GitHub Release URL | sha256 | 变更摘要`，与 GitHub 指向同一版本；Q5 认证完成后执行。
- **可回溯**：exe 内嵌版本资源；manifest 的 `commit` 与 Release tag 一一对应，任意 exe 可反查源码 commit。

### 9. 任务依赖图

```mermaid
graph LR
    T01[T01 基础设施<br/>配置/入口/打包] --> T02[T02 模型与解析层]
    T02 --> T03[T03 位号引擎与语义处理]
    T02 --> T04[T04 编排/导出/UI-CLI]
    T03 --> T04
    T04 --> T05[T05 测试/打包/发布验收]
    T01 -.版本与打包约定.-> T05
```

---

### 10. 验收映射表（R01–R15 → 模块 → 验证方法）

| 需求 | 负责模块 | 验证方法（可验证） | 任务 |
|---|---|---|---|
| R01 整合/UI简单/不区分AD版本 | `ui/web`, `pipeline`, `column_inferencer` | 主操作 3 个按钮无 AD 版本项；双击 exe 免安装；多版本列序/命名样本产出一致 | T01/T02/T04 |
| R02 区间解析与幂等 | `refdes.py` | 单测 `C33-C35`→3、`C9,C30,C41-C45`→7；删/加 `-` 后结果一致 | T03 |
| R03 英文逗号 | `refdes.to_ranges` | 输出串仅含 U+002C；输入中文逗号/全角空格被规范化 | T03 |
| R04 自然序+≥3合并 | `refdes.py` | 覆盖 R/C/D/Q/LED/IC/L/FPC/RF/USB/CN/F；`C41..C45`→`C41-C45`；`R73,R74` 不合并 | T03 |
| R05 一供→二供替代料 | `alt_linker.py` | 样本 R47/R49/R55 空序号空代号行归上一条主供，不占新序号 | T03 |
| R06 合并单元格 | `merged_resolver.py` | 表头/签字行/物料行合并区不丢列不错列；输出无空列 | T02 |
| R07 序号连续 | `renumber.py`, `constraints` | 样本 R14=11/R16=13/R17=15 与空序号纠正为 1..N；增删改后重算连续 | T03/T04 |
| R08 代号函数约束 | `constraints.py`, `bom_writer` | 强校验收敛到 count；公式版 N 列改代号即置⚠；格式/空格/符号不误判 | T03/T04 |
| R09 用量回填 | `renumber.recompute_qty`, `constraints` | `R67-R70,R73,R74`→6、`C9,C30,C41-C45`→7；替代行不分配 | T03 |
| R10 正反面识别 | `side_segmenter.py` | R1→A、R81→B、R78–R80 排除、备注 B面一致、R99 四层板判多层 | T03 |
| R11 多格式拖入 | `format_detector.py`, `sheet_reader.py` | 后缀写错/前导空格/大小写按魔数识别；非法文件给 E0002 不崩溃 | T02 |
| R12 先实现后验收+双端推送 | `pipeline`, `docs/RELEASE_PROCESS.md` | v1.0 exe 可验收；源码/逻辑入库；Release 可下载（受 Q5） | T05 |
| R13 工具自身同步追溯 | `version.py`, `CHANGELOG.md`, manifest | 每次迭代版本号+变更说明+commit+Release 对应 | T05 |
| R14 列语义按内容推断 | `column_inferencer.py` | 四类构造用例全过；序号/编码/单价/坐标不误判为用量 | T02 |
| R15 按编码合并+插件排序 | `pipeline`(P2 预留) | v1.0 不强制；v1.1 增 `consolidate()` 与 tht/smd 后置，回归样本 | T05(v1.1) |

### 11. 工程落地顺序建议（给工程师）

1. 先跑通 T02→T03 的单测（尤其 `refdes` 幂等与列推断四类用例），这是正确性的地基；
2. T04 中先实现 `pipeline.process()` 与 `bom_writer.write_static()`，让 CLI 端到端产出正确清单；
3. 再接 `write_formula_enhanced()` 与 WebView UI；
4. 最后 T05 打包与发布。每完成一步用 §10 对应行自检。

---

> 本架构不含具体物料数据；所有测试夹具仅用构造用例，符合知识库"不推送具体物料清单数据"要求。
