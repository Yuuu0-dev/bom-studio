# WB-W001 · BOM Studio 通用 BOM 清单整理工具

> 登记日期：2026-12-05 ｜ 归属 AI：workbuddy ｜ 状态：可用（v1.0.0 待用户验收）

---

## 1. 基本信息

| 字段 | 内容 |
|---|---|
| 工具名 / 编号 | BOM Studio / WB-W001 |
| 归属 AI | workbuddy |
| 路径 | `hardware/02_过程草稿/bom_studio/`（源码）；`hardware/04_交付成果/20261205_BOMStudio_v1.0.0/`（定稿与 exe） |
| 类型 | 桌面程序（单文件 exe + 免安装版源码通道） |
| 版本 | v1.0.0（tag `v1.0.0`，2026-12-05） |
| 依赖的规则与提示词 | `AGENTS.md`；`rules/trae/T00/T01/T06/T09/T11`；`prompts/02_硬件与BOM.md`（外部数据兼容性原则 + 跨源语义等价原则）；`prompts/03_研发技术.md`；`logic/L04`、`logic/L10`；`iterations/迭代规则.md` v1.2 第 9 节 |

## 2. 为什么做

用户桌面上 6 个既有工具（原理图自动编号 V4、BOM 清单生成器 v16.11、BOM 核对工具 v7、BOM_Export_Wizard V0.2.5/V0.3.0、材料清单整理工具 V41）各有所长但互不通用。需要一个 UI 简单、兼容性强、不区分 AD 导出版本的统一整理工具。

## 3. 做什么 / 不做什么

**做**：位号区间解析与升序合并、英文逗号、序号 1..N 全量重排、用量=位号数（工具内强校验 + 输出副本 Excel 公式/校验列双路兜底）、一二供替代料、合并单元格识别、A/B 面三级识别分段、xls/xlsx 按魔数识别、列语义按内容特征推断。

**不做**：联网选型、逆向 exe、改动只读原件、读取 AD 原生工程、CSV/PDF 输入、v1.0 输出 xls。

## 4. 关键实现与依赖

- Python 3.13.14；`openpyxl` / `xlrd` / `xlwt` / `PyInstaller` / `pywebview` / `pytest`。
- 无 tkinter，GUI 用 pywebview（系统 WebView2）+ `拖入整理.bat` CLI 兜底。
- 单一真相源 `RefDesSet`：解析→集合→去重→自然序→连续 ≥3 合并区间。
- 输出副本公式列 B/I/J/K/L/M/N/O（COUNTIF 序号、令牌数、区间补偿、校验值、用量校验、变更哨兵 EXACT、隐藏原值）+ 数据验证 + 条件格式。
- 只读原件：`01_原始材料/003/`、`BOM/`、`SCH CHECK/` 永不改动，输出一律新建文件。

## 5. 验证

- `python -m pytest tests/ -q` → **105 passed / 0 failed / 0 errors**。
- 真实样本 `XT-2631-X1（七寸屏）显示板材料清单.xls`：84 主供 / 7 替代 / 5 签字跳过 / A-B 分段 / 序号 1..84 / 用量=位号数 / 7 条替代归属正确。
- exe SHA256：`1111f4308caced284c4b79bfff689afea49e72efeb55d159cd1d203ae670b7d5`。

## 6. 版本与可追溯

| 版本 | 日期 | 内容 | 位置 |
|---|---|---|---|
| v1.0.0 | 2026-12-05 | 首版全部 P0（R01–R14） | GitHub Release `v1.0.0` + 飞书知识库 09 + 本地 `04_交付成果/` |
| v1.0.1 | 2026-12-05 | 双环境通用架构：启动器 exe 不读文件，读写下沉到白名单 `runtime/python.exe` 子进程；加密电脑与未加密设备同形态 | Git tag `v1.0.1` + GitHub Release + 飞书知识库 09 第 9 节 |

- GitHub：https://github.com/Yuuu0-dev/bom-studio
- Release：https://github.com/Yuuu0-dev/bom-studio/releases/tag/v1.0.0
- 飞书：https://rcn5ch61f4jf.feishu.cn/wiki/MtD3wbDmTi6jBlkIwW4cnn84nbe
- 版本链：CHANGELOG → Git commit + tag → Release（exe/源码/manifest/sha256）→ 飞书 09 与进度表 → 归档 zip 双端保存。

### 6.1 v1.0.1 双环境补充（用户反馈驱动）

- **根因**：加密软件按进程身份白名单放行透明解密。老工具 V41 为「.NET 启动器 + runtime/python.exe」子进程形态，白名单内可读明文 OLE2；PyInstaller 一体化 exe 不在白名单，读到密文头 `88 7D 1C..`（改文件名无效，排除文件名白名单）。
- **架构不变量**：启动器/bat 只转发参数，绝不 open 任何 xls/xlsx；所有读写发生在 `portable/runtime/python.exe`（3.12.10，自带 openpyxl 3.1.5 / xlrd 2.0.2）内；`support/` 与主工程 `app/` 同源。
- **QA 验证**：3.12 白名单 runtime 105 passed、系统 3.13.14 111 passed、真实样本 84 主供 / 7 替代 / 5 签字跳过，两环境结果一致。
- **诚实边界**：便携 runtime 无 webview/clr/tkinter，故 v1.0.1 初版加密电脑 GUI 不可用，走启动器 exe / bat / CLI；未加密设备保留一体化 exe 的 pywebview GUI。

> **已由 GUI 面板版取代（2026-12-05 收尾）**：上述「加密电脑无 GUI」结论作废。GUI 窗口本身不读 xls/xlsx，可放在启动器进程内；方案 A（本地 `ThreadingHTTPServer` + Edge/Chrome `--app=` 独立窗口）已实测通过。双击 `BOMStudio.exe`（`console=False`，PE subsystem=2）直接出 UI 面板：拖入区、选择文件、7 个整理选项、开始整理、打开输出文件、进度条、结果摘要卡、9 列预览、状态栏。所有表格 I/O 仍只在白名单 `runtime/python.exe` 内。详见飞书 09 §9.8/9.9。

## 7. 已知限制与可优化点

1. **企业文档加密 / DLP（v1.0.1 已适配）**：一体化未签名 exe 读 xls/xlsx 会拿到密文头（`88 7D 1C ?? 27 00 03 00`，尺寸 +4096）报 E0002；`python.exe` 读同一文件正常。根因是进程身份白名单，**不是解析代码缺陷，也不是可交付的最终结论**。v1.0.1 起改用「启动器只转发 + 白名单 `runtime/python.exe` 读文件」的便携形态，加密电脑与未加密设备同构；一体化 exe 仅保留给未加密设备。详见 6.1 与飞书 09 第 9 节。
2. 公式增强版 K 列为导出时静态补偿，改区间端点后需重跑工具重算；N 列变更哨兵可发现改动。
3. HTML5 拖拽依赖 pywebview 提供 file.path，失败自动降级为"选择文件"/bat。
4. v1.1 候选：R15 按编码合并 + 插件/贴片后置排序；输出 xls；Q1–Q4 拍板后调整；更多 AD 版本与格式兼容。
5. 可优化：给 exe 做代码签名以适配 DLP 白名单；把 DLP 密文头识别为专门的友好错误码。
