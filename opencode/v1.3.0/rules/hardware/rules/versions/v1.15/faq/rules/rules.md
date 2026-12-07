# 全局 Rules 入口

全局规则的唯一维护文件是 [`RULES_GLOBAL.md`](./RULES_GLOBAL.md)。

使用本目录的任何场景 Prompt 前，先加载 `RULES_GLOBAL.md`，再加载对应的 `prompts/*.md`。后续通过交互提出的规则调整统一写入全局文件，并在 [`ITERATION_LOG.md`](./ITERATION_LOG.md) 留痕，避免多个副本发生漂移。

