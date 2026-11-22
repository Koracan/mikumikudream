# 10: 没进来的东西被点名

**What to build:** 导入结束时状态行给一行总结：进来了几个模型、多少骨骼/表情/相机键，没进来哪些（附件、光照、背景、显示/隐藏的模型、读不到路径的模型、`.pmd`）。只报数不模仿，也不假装支持。

**Blocked by:** 07, 08

**Status:** done

- [x] 带附件的 .pmm 在状态行报"附件 N 未导入"
- [x] 光照、背景、显示键各报一项，数量与文件一致（没有的项不出现）
- [x] 缺路径的模型被点名到具体路径
- [x] 总结行的数字与 `state` 读到的实例/键数一致
- [x] 没有任何未导入项时不出现这一行

## 落地

读数（`tests/test_127_the_pmm_says_what_it_left_out.py`，真窗口 + 控制端口 + 插件在 `MMDM_DATA_DIR` 里，四份手拼 `.pmm`）：

- 富 `.pmm`（2 个模型落地、2 个附件、2 条光照键、背景视频启用 + 背景图停用、1 个模型显示键、一个缺路径、一个 `.pmd`）的状态行：
  `imported 2 model(s): 5 bone key(s), 2 morph key(s), 0 ik key(s), 0 camera key(s); not imported: 2 accessory(ies), light keys 2, background video bg/clip.avi (enabled), background image bg/plate.png (disabled), model display keyframes 1, models/not-here.pmx (no such file), <tmp>/stage.pmd (.pmd)`
- 逐格：
  - 附件：`2 accessory(ies)`，文件里正好 2 个。
  - 光照 / 背景 / 显示键：`light keys 2`、`background video bg/clip.avi (enabled)`、`background image bg/plate.png (disabled)`、`model display keyframes 1`，数量与文件一致。"没有的项不出现"由 sparse 那份（一个模型 + 一个缺路径，五类都没有）证明：整行只有 `models/not-here.pmx (no such file)`，五个短语一个都不在。
  - 缺路径：`models/not-here.pmx (no such file)`，路径就是文件里写的那一份；相对 `.pmm` 目录找不到就点名，不按文件名递归搜。
  - 数字：`imported 2 model(s)` 与 `state.instances` 的 2 一致；`5 bone key(s)` / `2 morph key(s)` 与把这次会话存成工程后数出来的键数一致（`state` 本身不发键总数，所以对的是"这次会话"，不是 `state` 的某个格子）。
  - 空：bare 那份（一个模型、无任何遗漏）点完之后状态行与点击前一模一样，没有新句子。
- 相邻一格：只有超宽骨骼名的 `.pmm` 走另一行 `<model>: 1 bone name(s) are over 15 CP932 bytes and are cut in the VMD`，不带总结（票 08 的范围）。

决定：

- 一句话两段：`imported ...; not imported: ...`。被遗漏项顺序固定（附件、光照、背景视频、背景图、显示键、逐模型注记），注记里每个模型一条，路径用 `os.path.normpath` 拼出来的那份。
- 光照只在文件里真有光照键时报：初始光照块不算"没进来"的东西，但 VMD 里没有光照段可写，所以只有键数 > 0 才值得说。
- 插件把这一句既 `print` 给控制台，也在有宿主时交给 `host.say`；没有宿主的测试进程里读 stdout，有宿主的窗口里读状态行。
- `host.say` 的那句话要等当前命令域关掉才发布到状态行（窗口的 `say` 在算子门里只记住，发布在门关时），所以测试是一次请求点行、下一次请求读状态行。这不是缺陷，是窗口既有的节奏。
- 附件 / 背景 / 显示键不导入：会话里没有对应的落点，票面也只要求把它们说出来。
