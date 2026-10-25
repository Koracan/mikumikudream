# 06: 把"一拍落两格"那条判据稳住，稳不住就删

**What to build:** `tests/test_174_the_beat_hands_over_and_draws_in_two_cells.py` 不稳定：它判的是"上传与绘制那一格每一拍恰好被记一次"，实测会读到 10 次对 9 拍（多出来一次）。它在**本批之前的提交上也会红**（`c5cc5105`，隔离跑 5 次红 2 次），在本批之后的提交上同样红 2 次 —— 不是这一批带进来的，但"测试本身不稳定比缺覆盖更差"，所以要么让它确定性地绿，要么把那一条删掉。

**证据（已测得的原样读数）**

- 本批之后（`9148290c`），隔离跑 5 次：`green / red(2) / red(2) / green / green`。
- 本批之前（`c5cc5105`）：`green / red(2) / green / red(2) / green`。
- 红时原话：`the display window: the upload-and-draw cell (viewport_beat_upload_and_draw) recorded 10 call(s) while the beat ran 9 time(s): that cell holds the upload and the drawing, never the hand-over`。

**Status:** ready-for-agent

- [ ] 先说清根因：那一次多出来的记账是产品真的多画/多重传了一帧，还是这一格把别的东西也记进去了（读产品那一份账与它的相位表，不许猜）
- [ ] 若根因是产品的真事（多画一帧），就地修产品并在票里说清；若是判据的口径问题，改成判"这件真事"而不是判一个会抖的总数
- [ ] 稳定判据的证明：隔离跑 **20 次全绿**，并且**带负载再跑 5 次全绿**（例如 `--pattern 'test_101*|test_174*' -j 14`，`test_101` 那条要跑两百多秒，正好当负载）
- [ ] 判据仍然能为它存在的那个理由变红：给出一个产品级反证（把交接的记账塞进那一格、或让那一拍多记一次），红里要能点名
- [ ] 若做不到上面两条，就删掉那条判据（模块只留稳定那部分），并在票里写清"删掉的是什么、因此少了哪一面的覆盖、为什么稳不住"
- [ ] 不许用"睡一会儿"冒充稳定：任何等待都要等在产品自报的读数上

## Comments
