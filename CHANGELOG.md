# 版本记录（可回溯）

> 每个版本对应一个 Git tag 与 GitHub Release；exe 以版本号命名，可从 Release 下载。
> 命名规范：`BOMStudio_v{MAJOR}.{MINOR}.{PATCH}_双环境通用版.zip`

---

## v1.4.2（2026-12-08）

- 状态：已交付（任意 BOM 通用识别）
- **Changed**
  - 列语义改为按表头精确名优先占位：`Description/LibRef → 子件名称`、`Comment → 参数`、`Footprint → 封装`、`Designator → 位号`、`Quantity → 数量`；Cadence 等无编码清单允许编码为空。
  - 子件编码只接受源文件真实编码，绝不再把封装/规格写进编码列（`C0603`、`SOD-323` 等）。
  - 名称识别改为「名称优先 → 物理单位 → 位号前缀 → 规格文字 → 词表兜底」，补齐电容/二极管/三极管/桥堆/芯片/继电器/接插件/光耦/压敏/热敏/晶振/蜂鸣器/电池/模块等类型。
  - 排序统一为「面别 → 线路板优先 → 器件类型 → 参数值升序 → 封装升序」，替代料始终跟随主供。
  - 参数解析修正：`100K` 不再被当作三位 EIA 码解析成 10Ω；`EE8.3-10mH`、`1mH-XTAL` 等按真实感值排序。
  - MARK 点 / QC / ROHS / LOGO / 高压标识 / 版本丝印二维码 / 测试点等非物料行不再输出为「贴片元件」。
  - `PCB板` 名称统一识别为「线路板」，固定排在各面最前，用量按 1 计。
- **Verified**
  - 8 份清单实测：2631-Z 112 行、2530-Z 63 行、2518-Z 95 行、2433-Z 56 行、XT-2620 64 行、Copy XT-2620 66 行、XT-2535 89 行、XT-2625 69 行。
  - 类型/参数/封装排序违规 0；输出无「贴片元件」；编码列无封装样式；基本用量公式与实际位号数不一致 0 行。
  - XT-2620 等带编码清单 50 行按现存量命中，编码保留；Cadence 无编码清单编码留空。

---

## v1.4.1（2026-12-08）

- 状态：已交付（拖拽体验修复）
- **Fixed**
  - 拖入输入框后立即显示文件名并变绿，不再因为企业加密环境下浏览器读到密文而弹出原生选择窗口。
  - 整理时改由白名单 `runtime/python.exe` 按文件名在桌面 / 下载 / 文档 / `Workplace\输入文件` / 系统临时目录中定位原始路径，绕开浏览器密文读取；只有定位失败时才回退一次原生选择。
  - 同名文件优先选择「内置数据」之外的原始文件；系统临时目录加入搜索范围，兼容 Outlook / 聊天工具拖出的附件。
  - 关闭面板窗口即退出 `BOMStudio.exe`，不再残留关不掉的后台进程。
- **Verified**
  - 浏览器实测：拖入 `2631-Z.xls` 立即变绿，1 秒内定位到原始路径；拖入现存量/仓库材料表同样立即变绿。
  - 点击「开始整理」完成 116 行 roundtrip，输出 `2631-Z_整理_v1.xlsx`，控制台 0 报错，未触发 `pick_file`。
  - `POST /api/close` 后 `BOMStudio.exe` 正常退出。

---

## v1.4.0（2026-12-07）

- 状态：已交付（极简界面 + 内置数据源）
- **Changed**
  - 主界面只保留「开始整理」「打开输出文件」两个按钮；标题改为随版本号自动更新的 `BOM Studio vX.Y.Z`。
  - 去掉副标题、所有「选择」按钮、路径输入框、整理选项与辅助设计文件区块。
  - 主拖拽区改为一行蓝色提示「拖入待整理的BOM进来」，拖入后变绿。
  - 三个数据源去掉标签与选择按钮，现存量 / 仓库材料表内置并预填为绿色。
- **Added**
  - `内置数据/` 目录；拖入新数据源并整理成功后按哈希对比自动写回，下次启动即为最新。

---

## v1.1.0（2026-12-07）

- 状态：已交付（可执行免安装 exe · GUI 面板版 · 汇总 7 条增量需求 + 3 份真实文件规则）
- 交付物：`02_过程草稿/BOMStudio_v1.1.0_双环境通用版.zip`
- **Added**
  - **v1.1 标准 8 列输出**（`app/export/bom_writer.py::write_v11`）：严格 `序号/代号/子件编码/基本用量/计量单位/子件名称/子件规格/备注`，面别不出现在输出；表头第 3 行、元信息 2 行、签字末行；基本用量输出整数（去小数点，N6）。
  - **替代料纵向合并**（N4）：主供与其替代料在 `A(序号)/B(代号)/D(基本用量)/E(计量单位)` 列按块合并，`C(编码)/F(名称)/G(规格)` 各自独立；合并虚值坐标由 `MergedResolver` 记录、`pipeline` 还原，替代料行不再被误判为主供。
  - **HTML 伪 xls 识别与读取**（`format_detector` 新增 `html_xls`；`html_xls_reader.py`）：现存量查询12.01.xls 实为 UTF-8 BOM + `<html>` 的 ERP 导出，数据行 `<td>` 不闭合；按 `<td` 切分、html.unescape、NFKC/零宽清洗，12766 行 × 15 列正确解析。
  - **4 级物料匹配引擎**（`material_matcher.py`）：现存量按子件编码精确匹配 → 仓库材料表按编码补查 → 现存量规格 ≥90% 相似 → 元器件基本类型兜底；只计原材料仓/辅料仓、空白数量按 0、同类多料取现存最多；仓库材料表按内容特征定位含编码 sheet（不为名为 `Sheet1` 的空表所误）。
  - **GUI 三大数据源入口**：面板新增「更新标准模板 / 现存量 / 仓库材料表」选择按钮；路径随 `--options` 透传白名单 worker；预览改 8 列、用量取整。
  - `ProcessOptions` 新增 `stock_path` / `catalog_path`；worker 新增 `--stock/--catalog/--template/--v10`。
- **Changed**
  - 默认写出走 v1.1 标准 8 列；`--v10` 或旧 API 保留 v1.0 九列/公式版，既有回归不受影响。
  - 版本号单一真相源升 `1.1.0`，构建脚本与 manifest 跟随动态版本。
- 验收：`python -m pytest tests/ -q` → **112 passed**；真实规范清单端到端：69 主供 / 13 替代 / 1 签字跳过，4 级匹配命中 42/2/2/36；输出 8 列、用量 int、49 个合并区无重叠；干净解压包 GUI 面板 `GET /` 200、v1.1.0 与 3 入口齐全、`POST /api/process` 成功。exe PE subsystem=2（无黑框）。

---

## v1.0.1（2026-12-05）

- 状态：待用户验收（双环境通用交付包 · GUI 面板版）
- 交付物：`02_过程草稿/BOMStudio_v1.0.1_双环境通用版.zip`
- **Added**
  - `portable/` 双环境通用包：白名单 `runtime/python.exe`（3.12.10）+ `support/`（app、main.py、worker.py、vendor）+ 顶层启动器 `BOMStudio.exe`。
  - `support/worker.py`：所有 xls/xlsx 读写收敛到白名单 python.exe 子进程，stdout 以 JSON 回传计数与导出路径（不输出物料明细）。
  - `launcher.py`：纯标准库启动器入口；无参数直接打开 GUI 面板，`--cli` 参数转发；**自身绝不读取表格文件**。
  - `gui_api.py` / `gui_main.py` / `web/`：本地 HTTP 面板（标准库 `http.server` + 系统浏览器 `--app=` 独立窗口）、JSON API、拖入预填、失败不退出、关窗自动退出。`worker.py` 新增 `--options` 与 `preview`，面板 7 个选项与 9 列预览真实生效。
  - `support/vendor/`：内联 openpyxl / xlrd / xlwt / et_xmlfile，脱离本机用户 site-packages 也可运行。
  - `portable/拖入整理.bat`，并更新 `scripts/拖入整理.bat` 优先调用白名单 runtime。
- **Changed**
  - 顶层启动器改为 `console=False` 的 GUI 面板版：双击直接出窗口，无黑框、无一次性选文件框；`--cli` 结果写入 `logs/launcher_cli.log` 备查。
  - GUI 方案定为「本地 HTTP（标准库）+ 系统浏览器 `--app=` 独立窗口」，零第三方依赖、不依赖 Edge WebView2 Runtime；复用 `app/ui/web/` 三件套（改造副本在 `portable/web/`，仅把 pywebview `js_api` 换成 `fetch('/api/xxx')`，HTML/CSS 结构不变，源码 GUI 与 QA 回归不受影响）。
  - `optional/` 单文件 exe 保持 `console=True`，仅作为未加密设备的命令行备用。
  - README 增加 GUI 面板用法、拖到 exe 图标、目录结构说明。
- **Fixed**
  - 用户第三次反馈的双击体验：此前 `console=True` 先闪命令行、无参数只弹一次系统选文件框、取消即退出，且拖文件到 exe 图标报 `unrecognized arguments`。现改为直接出面板、位置参数自动填入、失败提示区分「未选择文件 / 文件不存在 / 缺少 runtime 组件」且窗口保持打开可重试。
  - 整理子进程补 `CREATE_NO_WINDOW`，避免每次点「开始整理」弹出黑框。
  - 企业加密电脑上单文件 exe 读加密清单得到密文（`88 7D 1C …`）报 E0002：改由白名单 python.exe 读取，真实样本可正常整理。
  - `ColumnInferencer` 负向排除把 `Qty/Quantity` 里的字母 y 误判为 Y 坐标，导致英文表头 QTY 列得分 0.08 → E2001；短字母 token 改为整词匹配。
  - 真实 AD 样本的纯数字子件编码、前置元信息行、合并区替代行、位号形态闸门等交付前阻断问题。
- 验收：`python -m pytest tests/ -q` → 111 passed；真实样本 84 主供 / 7 替代 / 5 签字跳过 / 3 分段；构造样本 9 主供 / 1 替代。GUI 面板实测：Edge app 窗口加载 `GET /`、`/app.js`、`/style.css` 并发出 `POST /api/version`、`GET /api/initial`，拖入文件自动填入。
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
