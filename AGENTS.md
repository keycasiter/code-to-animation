# 维护 code-to-animation

本文件适用于修改技能包和评测。制作动画时按 SKILL.md 选择所需参考，评测样例与评分答案只用于维护。

- 修改前读 [eval/protocol.md](eval/protocol.md)，冻结独立旧版、目标评分项、预期改善和不可退化项。先在旧版复现，再改生产文件。
- 每次改动执行 `python3 -B -m unittest discover -s eval` 和 `python3 -B eval/run.py auto`。新增能力须有稳定 ID、具体反例和可复查证据。审查 changed 与 unmapped 后逐文件更新范围清单。
- 发布技能升级前按协议做配对盲评，执行 `python3 -B eval/run.py full --base "$BASE" --evidence "$PAIR" --out "$REPORT"`。仅当 release 为 true 且复核过真实证据，才可宣称完整通过。禁止用空表、旧作品、替身或调整门槛消除失败。
- 评测器变动同样测试通过、失败、证据缺失和单项退化分支。保留旧版的失败记录。记录仍未验证的范围。

## 成熟度评估
评估能力成熟度时使用 eval/protocol.md 的独立盲审流程。制作与协调者不评分。每位评审使用全新、不继承对话的 Agent 上下文与单独匿名材料目录。不能隔离时只报告工程实测和缺失条件，不用同一上下文扮演多位评审。Agent 票、真人观测和发布判定分列。
