# 05: report 与 host 与 format 与 bake 与 runtime 迁干净

**What to build:** 这五片按同一形状迁移并加进目录表；这里的加号大多在"这个文件为什么读不进来"的长句里，以句子边界为界，不顺手改措辞。

**Blocked by:** 02, one-json-reader/05

**Status:** resolved

- [x] 五片里没有加号拼文本；进 lint 的目录表且规则绿
- [x] 随包清单、工程文件、端口消息的字段与内容与改前一致
- [x] 诊断句子逐字不变（只换拼装方式）
- [x] 导出与启动的一次性文档仍由同一处写出端落字节

## Comments

- s r
- b1adb27a src/report, src/host, src/format, src/bake and src/runtime are clean (263 sites, 17 snprintf, 47 to_string), all five entered the table, every diagnostic is byte-identical by a literal-and-slot skeleton, and the stale pointer at the moved writer was fixed in its own commit (3ab1970b).
