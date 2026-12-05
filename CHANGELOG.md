# 版本记录（可回溯）

> 每个版本对应一个 Git tag 与 GitHub Release；exe 以版本号命名，可从 Release 下载。
> 命名规范：`BOMStudio_v{MAJOR}.{MINOR}.{PATCH}_双环境通用版.zip`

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
