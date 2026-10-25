# 07: 把写一张窗口 PNG 那条判据稳住，稳不住就删

**What to build:** `tests/test_98_mcp_can_act.py` 里 `TheScreenshotVerbWritesTheWindowTest.test_it_writes_a_png_the_size_of_that_window` 在满载的全量档（`-j 14` / `-j 8`）里偶发红：`AssertionError: 2 != 0 : the real window refused the screenshot`。隔离跑 3/3 绿（本批之前之后都一样），所以它红的是"真窗口还没准备好就被要求截图"这一类抖动。

**Status:** ready-for-agent

- [ ] 先说清根因：那一跑退出码 2 是从哪一句拒绝出来的（读产品自己的那句拒绝，别猜），以及它为什么在负载下更容易出现
- [ ] 改成等在产品自报的读数上（例如窗口那条读数说它准备好了再截图），或换一条不受"窗口还没画完"影响的判法；**不许**用固定睡眠
- [ ] 稳定判据的证明：隔离跑 **20 次全绿**，带负载再跑 5 次全绿（`--pattern 'test_101*|test_98*' -j 14`）
- [ ] 判据仍然能为它存在的那个理由变红：一条产品级反证（例如头less 窗口那一条已存在；真窗口这一条要有"写不出/写小了"时的具名红）
- [ ] 若做不到，就删掉那一条（保留同模块里稳定的那些），并写清删掉的是哪一面覆盖、为什么稳不住
- [ ] 别动同模块里其它用例的判法

## Comments
