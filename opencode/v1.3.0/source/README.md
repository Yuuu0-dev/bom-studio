# BOM Studio · 通用 BOM 清单整理工具

> 工程代号：`bomstudio` ｜ 建立：2026-12-05 ｜ 当前版本：v1.0.1（双环境通用版 · GUI 面板版，待验收）

## 一句话介绍

把任意 AD 版本导出的 `.xls` / `.xlsx` 材料清单，通过「选择/拖入 → 一键整理 → 打开输出文件」三步，产出位号规范、序号连续、用量准确、按 A/B 面分组且含一供二供替代料的整洁 BOM。

## 为什么做这个工具

现有 6 个工具各有侧重（自动编号、清单生成、清单核对、导出向导、材料整理），但都存在版本依赖或格式限制。本工具把它们的核心能力整合成一个 UI 简单、兼容性强、不区分 AD 版本的独立程序。

## 核心能力

| 能力 | 说明 |
|---|---|
| 位号区间解析 | `C33-C35` 识别为 3 个器件；删除/恢复连接符仍能识别 |
| 升序与合并 | 位号自然升序；连续 ≥3 个自动合并为 `-` 区间 |
| 英文逗号 | 中文逗号、全角空格统一为英文逗号 |
| 序号重排 | 从 1 开始连续；任意增删减改后自动重排 |
| 一二供替代料 | 按主供 → 替代顺序附加，替代行不占新序号 |
| 合并单元格 | 正确识别表头/签字行/物料行的合并区域 |
| 函数约束 | 工具内强校验 + 输出副本可选 Excel 公式 |
| 正反面识别 | 标题行优先 → 备注辅助 → PCB 层兜底 |
| 多格式拖入 | `.xls` / `.xlsx`，按魔数识别，文件名前后空格不影响 |

## 快速开始（v1.0.1 双环境通用包 · GUI 面板版）

**解压 `BOMStudio_v1.0.1_双环境通用版.zip` 后保持目录结构完整，不要单独搬走 exe。**

| 用法 | 操作 | 适用环境 |
|---|---|---|
| **图形界面（推荐）** | 双击 `BOMStudio.exe` → **直接打开工具面板**（无黑框、无命令行）→ 选择/拖入 → 开始整理 → 打开输出文件 | 全部 |
| 拖到 exe 图标 | 把 `.xls/.xlsx` 拖到 `BOMStudio.exe` 图标上 → 面板打开并自动填入该文件 | 全部 |
| 拖入整理（脚本） | 把 `.xls/.xlsx` 拖到 `拖入整理.bat` 图标上，结果在 `out/` | 全部 |
| 命令行 | `BOMStudio.exe --cli 材料清单.xls --out 输出目录` | 全部 |
| 直接调白名单 Python | `runtime\python.exe support\main.py --cli 材料清单.xls --out out` | 全部 |
| 单文件 exe（备用） | `optional\BOMStudio_v1.0.1_win64.exe --cli ...` | **仅未加密设备** |

启动器 `BOMStudio.exe` 自身**绝不读取表格文件**：它用标准库起一个只绑定 `127.0.0.1`
的本地 HTTP 服务，再用系统浏览器的 `--app=` 模式打开无地址栏 / 无标签页的独立窗口
（视觉上就是原生工具面板）。面板上的「开始整理」只把路径透传给
`runtime\python.exe support\worker.py`，由白名单 python.exe 完成解析与导出。

这是刻意设计：企业加密软件按「进程白名单」放行，白名单内的 `runtime\python.exe`
读取加密清单时可透明解密（拿到明文 OLE2），而未加白的一体化 exe 只能读到密文并报 `E0002`。因此：

- **加密电脑 / 未加密设备**：共用同一份双环境包，行为完全一致。
- 顶层启动器为 `console=False`（双击无黑框、不出命令行）；`--cli` 结果写入 `logs/launcher_cli.log` 备查。
- `optional/` 里的单文件 exe 保持 `console=True`，仅作为未加密设备的命令行备用；加密电脑上不要用它读原件。
- 输出一律新建文件，命名 `<原文件名去空格>_整理_v1.xlsx`，绝不改动 `01_原始材料/003/` 原件。
- GUI 面板零第三方依赖：**不需要 Edge WebView2 Runtime**，Windows 自带的 Edge / Chrome 即可；整理子进程加了 `CREATE_NO_WINDOW`，不会闪黑框。
- 失败提示明确区分「未选择文件 / 文件不存在 / 缺少运行组件」，窗口保持打开可直接重试。

常用参数：`--no-formula` 只输出标准 9 列；`--version` 查看版本。

## 目录结构

```
bom_studio/
├── README.md / CHANGELOG.md        说明与版本记录
├── PRD_v1.md / ARCH_v1.md           需求与架构
├── app/                            源码（领域核心 / 导出 / UI / CLI）
├── main.py                         源码入口（GUI / --cli / --version）
├── build.spec                      单文件 exe（未加密备用）打包配置
├── portable/                       ★ v1.0.1 双环境通用包打包源
│   ├── BOMStudio.exe                顶层启动器（console=False，只开面板不读表格）
│   ├── launcher.py / launcher.spec  启动器入口与打包配置
│   ├── gui_api.py / gui_main.py     面板 API 与本地 HTTP / 浏览器 --app 启动
│   ├── web/                          index.html + style.css + app.js（fetch 版）
│   ├── runtime/                     白名单 python.exe（3.12.10）+ 运行库
│   │   └── python312._pth            必须含 ../support、../support/vendor、import site
│   ├── support/                     本项目 app/、main.py、worker.py
│   │   └── vendor/                   openpyxl / xlrd / xlwt / et_xmlfile
│   └── 拖入整理.bat                  拖入即用
├── scripts/                        源码侧的打包/拖入脚本
├── tests/                          QA 回归测试
└── dist/                            未加密环境备用单文件 exe
```

## 工作原则

1. **只读原件**：`01_原始材料/003/` 与 `BOM/`、`SCH CHECK/` 下的文件永不改动；输出一律新建文件。
2. **内容特征优先**：列身份由数据不变量决定，表头文字仅作弱提示。
3. **读文件进程可信任**：双环境包把所有表格 I/O 收敛到白名单 `runtime\python.exe` 子进程。
4. **双端可追溯**：每次迭代的 PRD/架构/源码/exe 同步到飞书知识库「09 · BOM整理工具」与 GitHub Release。

## 相关文档

- 飞书知识库：https://rcn5ch61f4jf.feishu.cn/wiki/MtD3wbDmTi6jBlkIwW4cnn84nbe
- 本地知识库源：`hardware/03_内容底稿/项目知识库/09_BOM整理工具.md`
- GitHub 仓库：https://github.com/Yuuu0-dev/bom-studio （已授权并创建，源码/exe/版本 Release 同步至此）
- GitHub 任务与推进：仓库 Issues + Milestones（v1.0 里程碑承载 T01–T05）

## 版本

见 `CHANGELOG.md`。
