# WB-T005 AD 快捷键库站点（FunctionWeb）

**编号**：WB-T005 ｜ **状态**：可用 ｜ **归属 AI**：Trae ｜ **建立**：2026-11-26

## 路径与类型

| 项 | 内容 |
|---|---|
| 站点 | `AD Shortcuts`，Site ID `37m1paxndh7rplqjt1s` |
| 地址 | https://37m1paxndh7rplqjt1s.traesite.cn/ |
| 部署类型 | `function-web`，Node.js 20，端口 8000 |
| 源码位置 | `hardware/04_交付成果/ad-shortcuts-site/` |
| 运行时 | `server.js`（CommonJS，无第三方依赖）+ `public/` |
| 内容基线 | `content.json`（随包发布） |
| 离线版 | `hardware/04_交付成果/20261126_AD快捷键库_离线版_v1.0.1.html`（单文件只读，解决 traesite.cn 外部打不开） |
| 离线公开站 | `AD Shortcuts Offline`，Site ID `37m31n4nwh3hzwji1dh`，https://37m31n4nwh3hzwji1dh.traesite.cn/ （StaticWeb，所有人可见） |
| 飞书文档 | https://rcn5ch61f4jf.feishu.cn/wiki/AKR9wlcxniHshKkfzFicflj6nCe （WorkBuddy 项目知识库，v1.0.2 完整文档） |
| 源码归档 | `hardware/04_交付成果/20261126_AD快捷键站_项目归档_v1.0.2.zip`（build.sh 令牌副本已脱敏） |
| 令牌 | `build.sh` 中以 base64 生成 `secret.json`，源码不存明文；运行态优先读 `AD_TOKEN` |

## 依赖的规则与提示词

- `rules/trae/T08`：稳定链接、访问策略、移动端兼容
- `rules/trae/T09`：做工具前查工作台、做完登记
- `prompts/03_研发技术.md`：FunctionWeb / 静态文件服务 / Secrets 注入 / PowerShell BOM
- `prompts/06_3D建模与AD_SolidWorks.md`：AD 领域语境

## 目的与解决的问题

Altium Designer 快捷键分散在原理图库、原理图、PCB 封装库、PCB 编辑器四类界面，缺少一个可在线维护、能追溯版本、又能一键跳转参考资料的个人库。本工具把五块内容放在同一页面，支持在线编辑与 AI 脚本更新，并在每次保存后自动生成版本历史。

## 功能

| 路由 / 能力 | 鉴权 | 说明 |
|---|---|---|
| `/` | 无 | 单页界面，内容通过接口加载，不在 HTML 内联 |
| `/api/health` | 无 | 存活、Node 版本、站点版本、存储来源 |
| `/api/meta` | 无 | 站点版本与鉴权状态 |
| `/api/content` | 站内头 | 需 `x-ad-client: web` + 同源；按 IP 限流 |
| `/api/admin/content` | 令牌 | `GET` 读全量；`PUT/POST` 发布并自动生成版本历史 |
| `/api/admin/export` | 令牌 | 导出 `content.json` 用于永久发布 |
| `/api/admin/status` | 无 | 只回报鉴权开关与存储来源 |

- 内容模型：`schlib` / `sch` / `pcblib` / `pcb` / `links` 五个区域；前四个为快捷键条目，`links` 为链接条目。
- 版本历史：服务端比对旧内容与新内容的差异，仅对变化区域递增版本并追加记录（新增/修改/删除数量 + 说明 + 来源），前端和 AI 脚本无法绕过。
- 前端：卡片/表格双视图、分类分组、模糊搜索（子串 + 子序列，支持跨区域）、链接导入（JSON/Markdown/分隔符）、版本历史抽屉、亮暗主题。
- AI 更新：`scripts/edit.mjs` 提供 add/remove/import/list，写入时同步生成版本历史。
- 防爬：`noindex/nofollow/noarchive`、`robots.txt` 全禁、内容接口自定义头 + 同源校验、IP 限流、管理失败限流；无公开批量导出。

## 迭代过程

| 版本 | 时间 | 变更 |
|---|---|---|
| v1.0 | 2026-11-26 14:07 | 首版上线：五大区域框架、在线编辑、自动版本历史、链接区导入、模糊搜索、令牌鉴权与防爬 |
| v1.0.1 | 2026-11-26 14:59 | 录入 217 条快捷键 + 9 条链接，按 AD19/20 官方文档与 CSDN / 博客园 / 电子发烧友热门帖分类 |
| v1.0.2 | 2026-11-26 16:16 | 修复版本历史抽屉 × 无效：补全局 `[hidden]{display:none!important}`（`.drawer{display:flex}` 覆盖了 hidden 属性）；新增离线单文件版与飞书完整文档/源码归档 |
| v1.0.3 | 2026-11-26 18:35 | 离线单文件版独立发布为公开静态站点：新建 Site `AD Shortcuts Offline`（`37m31n4nwh3hzwji1dh`），部署 `dep_6b080b648b05caddf7692448`，任何获得链接的人可访问 |
| v1.0.4 | 2026-11-27 17:20 | 新增第六区域 `personal`（Personal Shortcut Area），位于 PCB Shortcut 与链接区之间，字段/版本历史/编辑/搜索与其他快捷键区完全同构；`content.json`、`server.js`（AREA_DEFS）、`public/app.js`、`scripts/edit.mjs` 同步更新，内容版本 1.0.2；主站 `dep_6b094a63ba707941ad74960d`、离线公开站 `dep_6b094a9c4f93776e50b3d7f6` |
| v1.0.5 | 2026-11-27 17:35 | 管理登录改进：令牌由服务端校验、与设备无关；新增「在此设备保持登录」（localStorage，默认仅会话）；退出同时清除 session 与设备存储；主站 `dep_6b094e6034bf068bd0b7ed9a` |

## 可优化点

- 平台运行态写入仅在当前实例有效，重启/回收后回到 `content.json` 基线；需要永久保存须导出后重新发布。
- 多实例不共享内存，运行态内容可能因实例不同而不一致；如需强一致必须接外部持久存储。
- 链接概述目前由“标题 + 域名 + 标签”自动生成，未抓取目标网页真实标题/描述（避免外部请求与跨域问题）。
- 平台截图刷新报 `INVALID_SCREENSHOT`，属平台侧问题，不影响站点。
- 后续可增加导入 Excel/CSV、快捷键冲突检测、按 AD 版本标注适用性。
