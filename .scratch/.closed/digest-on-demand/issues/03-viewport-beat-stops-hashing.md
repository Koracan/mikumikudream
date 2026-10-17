# 03: 视口那一路每拍不再哈希

**What to build:** 常驻那一拍（实时预览：世界推进 + 装配 + 交给窗口 + 画出去）不再算任何摘要。装配的 per-buffer 摘要与场景指纹由"点名才算 / 由身份回答"取代；每帧那一路指纹退出产品路径（它只剩两个读者：点名，以及一条**具名检查**）；屏幕那一行不再显示摘要；帧缓存的自证从产品里删掉。

**Blocked by:** 01

**Status:** landed

- [ ] 常驻那一拍：同一括号里，**喂给 sha256 的输入字节数降到 0**（贴原始读数行；`viewport_assembly` / `evaluation_replay` / `real_time_world_advance` 三格的 `ms` 与 `calls` 前后对照）。
- [ ] "这一批字节是不是同一批"（上传账与去重）改由**身份**回答；既有"窗口看见的 == 点名要的那一份"判据仍绿，或按点名形状改写并在票面点名理由。
- [ ] "回擦到任意帧 == 从起始帧连续跑到该帧"（逐位相同）改由**具名检查**守：点名时跑，喂缓存损坏仍能红。
- [ ] 屏幕那一格显示**身份**（不是摘要），真窗口探针那一行跟着改，探针那几条判据仍绿。
- [ ] 反证：把身份换成"恒等"（不随世界变）⇒ 去重/上传账那条判据必须红。
- [ ] 帧缓存注入那条判据改成点名形状之后**仍能红**。

## Comments

- 落地：分支 `feat/dod-03-viewport-beat-stops-hashing`（`492622e` → rebase 到含票 02 的 main 后为 `4754af2` → 再 rebase 到含 PHILOSOPHY 的 main 后为 `f603e39`），已 fast-forward 进 main。rebase 解冲突的逐处说明见分支提交与交接消息。
- 常驻那一拍：`Sha256::update` 插桩读数（真显示窗口、实时预览、括号里只有节拍器，插桩已撤）**347 MB/6 s → 0 字节**。
- 复核（tech lead，自己写的脚本、同一括号、不加插桩）：未改动那份 build `viewport_assembly` 17.89 + `real_time_world_advance` 9.18 ms/拍 → main 上 **2.80 + 1.39 ms/拍**；`evaluation_replay` 两边都是 0。
- 具名检查（回擦逐位不变 / 缓存交回另一帧）点名时才跑，红臂仍能红并点名；身份做常量 ⇒ 新判据 `test_110` 的那条"常驻那一拍不是冻的"必须红（实现者自己发现该洞并补的判据）。
- 集成：main 上 `mise run test` 快档 2365 绿（`build/test-results/20261011T131205Z-fast-j8.txt`）。

## Comments（续）

- 返工（票 04 的第一次 `mise run pack` 抓到）：`tools/check_portable.py` 那两条窗口路径判据仍把 `[STEP] upload=` 当**内容**读，而它自本票起是身份串（含只增的 `sequence`/`edit` 计数器）⇒ 同一帧两次读必然不等、打包不产 zip。已在 `.dsh/wt/dod-03b`（分支 `feat/dod-03b-pack-criteria-name-the-bytes`）按本票在 `test_107` 用过的同一形状改判。

## Comments（续 2：全量档那一轮的返工）

- **03b**（`8ba56dc`，rebase 后 `8917cdf`）：`tools/check_portable.py` 那 4 条窗口路径判据按本票在 `test_107` 用过的同一形状改判（内容读探针自己点名算出来的 `conclusion_batch_sha256` + 帧号，身份只判形状，缺格是红）；顺手改掉 `tests/test_15`（两处，其中一处自本票起**永远红**、只是快档不收）、`tests/test_59`（两处）、`tests/test_62`（一处）。`mise run pack` 从"不产 zip"变 **rc=0**（zip 29 129 991 B，判据 0 条 FAIL）。
- **03c**（`912da86`）：全量档那 9 条红里的 6 条（`test_60` 1 / `test_61` 5）+ 另外 6 处**恒真或必红**的读数（`test_62` / `test_65` / `test_66` / `test_116`）一并改成读点名摘要；新增 `tools/window_batch.py`（身份形状与那几格的解析，唯一一份实现，`check_portable` 从它取）。逐处点名表（105 个候选行）在它的回报里。
- **03d**（`0a9d232`）：产品侧那格恒 0 的 `upload_same`（拿摘要与身份比）改成两枚**内容摘要**比；那一趟的几何哈希只算一遍、两条结论行（`[GIZMO]` / `[VIEWPORT]`）共用。
- **03e**：`src/gui/main.cpp` 那条 "the widget and the probe must read the SAME verdict" 守卫也在比身份 ⇒ "装配序号差一步、字节相同"被读成缺陷；正在改判为比**内容摘要**（`sequence` 那一格留在身份里：`shell.cpp` 的常驻去重靠它）。
- 复核（tech lead）：main 上 `test_60/61/62/65/66/80/116` 共 **186/186 绿**；全量档 `2766 例 2765 绿`（唯一那条红就是 03e 要修的那处）。

## Comments（续 3：全量档把守住了）

- **03e**（`ab7f8c6`，rebase 后 `991491f`）：`src/gui/main.cpp` 那条 "the widget and the probe must read the SAME verdict" 守卫原本比**身份串** ⇒ "装配序号差一步、字节相同"被读成缺陷；改成比**两枚内容摘要**（结论那一枚由调用方算一次、与 `[GIZMO]`/`[VIEWPORT]` 两行共用；控件那一枚在守卫里读一次）。
- **03f**（`4780ea7`）：上一条改完之后，**全量档**那条 `test_66.RealWindowTest` 仍然红（`2765/2766`）。归属实验：**未改动的基**上同一条 `mise run test --tier full` = `2747/2747 绿` ⇒ 是我们的。诊断（带插桩原始读数）：op 一返回就把结局那一批交给控件（`shell.cpp:877`），紧接着 `sync_resident_beat()` 可能装上常驻那一拍（`shell.cpp:893`），而旧守卫是在**几十毫秒之后**才读控件 ⇒ 那一拍（实时预览下按设计"继续走一拍并把世界交给窗口"）落进这段窗口时，控件手里就是**下一拍**那批字节 → 误报；负载把这个窗口拉长 ⇒ 必现。修法：控件那一枚改成**op 交接那一刻**读（`run_window_op` 一返回就读），守卫比这两枚摘要。**判别力**：把 `show_the_session_now(...)` 掐掉（临时反证）⇒ 6/6 红并点名（控件 `e3b0c442…` 空场景 vs 判词 `ec1b0af6…`）；前提收窄了一处（"op 之后很久控件还拿着它"在实时预览下本就不成立）已在它的回报里写明。
- **最终全量档（tech lead 在 main 上跑）**：`2766 例 / 2766 绿 / 0 红`（`build/test-results/20261011T174122Z-full-j8.txt`）。
