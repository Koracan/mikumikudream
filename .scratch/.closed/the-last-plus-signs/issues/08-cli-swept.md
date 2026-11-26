# 08: cli 迁干净

**What to build:** 命令行那一片迁移并加进目录表；样机与 IO 自检不在这张票里（它们永远在规则之外）。

**Blocked by:** 02

**Status:** resolved

- [x] 命令行里没有加号拼文本；进 lint 的目录表且规则绿
- [x] 会话手势那几条拒绝与公告逐字不变
- [x] 样机与自检目录没有被加进规则表

## Comments

- s r
- 1e82dea8 src/cli is clean and entered the table; the session-gesture refusals and the announcements are byte-identical, and neither the mockups nor the IO self-check were added to the rule.
