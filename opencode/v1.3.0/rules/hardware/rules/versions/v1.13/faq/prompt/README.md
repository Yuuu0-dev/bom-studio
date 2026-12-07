# 场景 Prompt 使用说明

这些 Prompt 都继承根目录的 [`RULES_GLOBAL.md`](../RULES_GLOBAL.md)。使用时先选择最接近用户目标的场景，再把用户原话填入“用户输入”位置；如果多个场景都适用，优先选择用户明确要求的任务类型。

## 场景索引

| 文件 | 适用场景 |
|---|---|
| `01-general-qa.md` | 日常事实问答、概念解释、快速咨询 |
| `02-writing-editing.md` | 写作、改写、润色、校对、结构调整 |
| `03-research-analysis.md` | 资料检索、证据整理、深度分析、报告 |
| `04-coding.md` | 编程、调试、代码审查、技术方案 |
| `05-planning-decision.md` | 计划、比较、决策、风险评估 |
| `06-learning-tutor.md` | 学习、辅导、练习、知识迁移 |
| `07-translation.md` | 翻译、本地化、双语改写 |
| `08-summary-meeting.md` | 摘要、会议纪要、行动项提取 |

## 交互优化

对某个场景提出反馈即可迭代，例如：

- `优化“日常问答”Prompt：以后涉及步骤时必须附验证方法。`
- `这个回答太长，把研究分析场景的默认输出压缩成 5 个要点。`
- `新增场景：客服投诉回复，语气专业但不推诿。`

具体修改记录见根目录 [`ITERATION_LOG.md`](../ITERATION_LOG.md)。

所有场景还遵循全局规则中的风险分级和闭环协作：低风险任务直接推进；可能影响方向、输入闭环或结论的任务进行必要的软交互；可能影响其他应用、关键文件或系统稳定性的动作先暂停并确认。

复杂任务的过程记录在根目录 [`TASK_STATE.md`](../TASK_STATE.md)，问题和方法演进记录在 [`PROBLEM_LOG.md`](../PROBLEM_LOG.md)，能力限制和外部协作建议见 [`CAPABILITY_BOUNDARIES.md`](../CAPABILITY_BOUNDARIES.md)。

