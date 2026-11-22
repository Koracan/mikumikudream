# 10: 说清楚什么没进来

**What to build:** 导入完在状态行用 `host.say` 说一句：进来了几个模型、几根骨骼键、几个表情键，以及被遗漏的东西——特效附件、光照键、背景视频 / 图片（含启用与否）、模型的显示键、找不到的路径、`.pmd`。什么都进来了就不说。超过 15 字节的骨骼名走同一句话的另一行。

**Blocked by:** 08

**Status:** done

- [x] 一行文字包含被遗漏项与数量
- [x] 空器用 `host.say` 在状态行说一句
- [x] 行内容包含被遗漏项与数量，空时不说

## 落地

读数（`tests/test_127_the_pmm_says_what_it_left_out.py`，真窗口 + 控制端口 + 插件在 `MMDM_DATA_DIR` 里）：

- 富 `.pmm`（2 个模型落地、2 个附件、2 条光照键、背景视频启用 + 背景图停用、1 个模型显示键、一个缺路径、一个 `.pmd`）→ 状态行：
  `imported 2 model(s): 5 bone key(s), 2 morph key(s), 0 ik key(s), 0 camera key(s); not imported: 2 accessory(ies), light keys 2, background video bg/clip.avi (enabled), background image bg/plate.png (disabled), model display keyframes 1, models/not-here.pmx (no such file), <tmp>/stage.pmd (.pmd)`。
- 只有一个超宽骨骼名的 `.pmm` → 状态行是 `<model>: 1 bone name(s) are over 15 CP932 bytes and are cut in the VMD`，不带 summary。
- 什么都进来的 `.pmm` → 状态行与点击前一模一样（没有新句子）。
- 计数与实际一致：5 根骨骼键 = 两个落地模型的初始键 + 一根普通键（测试用 `tracks.bone_key_rows` 从同一份字节算出来对账）。

决定：

- 一句话，分两段：`imported ... ; not imported: ...`。被遗漏项的顺序固定（附件、光照、背景视频、背景图、显示键、逐模型注记），注记里每个模型一条，路径用 `os.path.normpath` 拼出来的那份。
- 光照只在文件里真有光照键时报（夹具里光照初始块不属于"没进来"的东西，它照样在 MMD 里，但 VMD 里没有光照段可写——所以只有键数 > 0 才值得说）。
- 插件把这一句既 `print` 给控制台，也在有宿主时交给 `host.say`；没有宿主的测试进程里读 stdout，有宿主的窗口里读状态行。
- `host.say` 的那句话要等当前命令域关掉才发布到状态行（窗口的 `say` 在算子门里只记住，发布在门关时），所以测试是一次请求点行、下一次请求读状态行。这不是缺陷，是窗口的既有节奏。
- 附件 / 背景 / 显示键不导入：会话里没有对应的落点，票 10 的清单也只要求把它们说出来。
