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
