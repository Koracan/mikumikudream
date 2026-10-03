
- 2026-10-03（技术负责人，全量档第一次跑到这里）：**票 13 在 tests/test_63_export_baked_vmd.py 里留了一条永远会 ERROR 的判据。**
  tests/test_63_export_baked_vmd.py:587 的断言消息写着「四个菜单按 objectName 都在（…）」却带 \`% blob\`，
  消息里没有占位符 ⇒ **无论断言真假都抛 TypeError: not all arguments converted during string formatting**。
  实测内容本身是对的（rc=0、key widgets=13/13、四个菜单 objectName 都在），坏的只是消息。
  为什么一直没被发现：test_63_export_baked_vmd 在 tests/run_all.py 的 FULL_TIER_ONLY 里，
  票 13 与票 05 的验收都只跑快档，而全量档自票 13 合入之后没再跑过 —— 这正是全量档存在的理由。
  处置：随票 05 的全量档修复一并改掉（消息补一个占位符 + 反证「抹掉一个菜单 objectName 必须红」）。
  教训写在这里：**判据的消息里带 \`%\` 就要有占位符**，否则它自己就是一颗地雷。

