# 25: 交错轨道的 VMD —— 内部动作模型要能表示「文件里的扁平记录顺序」

**What to build:** 让**真实 MMD 动作**里「不同骨名的记录交错出现」这种文件也能被读进来、原样写出去
（进而 `collapse` 的逐字节基线检查不再拒绝它）。

**Status:** ready-for-agent

**Blocked by:** None —— 但它是**票 10/11 的前置**：真实动作文件在这条限制下会被正当地拒，于是「整段动作转换 → 塌陷导出」在真资产上跑不通。

**发现于**：票 23。`src/io/vmd_reader.cpp` 现在按文件里的原始出现顺序建**每条轨道内部**的键，
但内部动作模型（`core/scene.h` 的 `Motion`）的表示是「**按骨名分轨**」的；
当源文件把两条轨道**交错**写（真实产物 `tok.vmd` 就是：文件里 `棒@10, 支点@0, …` 混着走），
内部分轨之后再也复原不出原来的记录顺序 ⇒ `io::write_vmd` 写出来必然不同 ⇒
`collapse` 的「先重编码、再与源文件原始字节比」基线检查**正当地拒绝**（这正是判据没被放宽的证据）。

## 要做的事

- [ ] 让内部表示能承载「文件里的**扁平记录顺序**」（例如给 `Motion` 加一条记录级顺序索引，
      或让塌陷走文件级快照 —— 两条路自己选，报告里写清代价）。
- [ ] 正向验收：真实产物 `.dsh/ground/collect*/**/*.vmd` 里那份交错的（`tok.vmd`，首差曾是 byte 354）
      **整文件读→写 `cmp` 相同**；并给一份**手工造的、刻意交错且轨道内不升序**的样机（测试内按字节手写，
      别动 `assets/fixtures` 的 sha）也 `cmp` 相同。真值现场走 `tests/ground_truth.py`（不在本机 ⇒ skip 契约）。
- [ ] `collapse` 对这类文件**不再拒绝**（基线检查通过）。
- [ ] **反证**：把「扁平顺序」去掉（退回按骨名分轨输出）⇒ 上面两条**必须红**（先红 → 还原 → 绿）。
- [ ] **判据一个字都不许放宽**：`collapse` 的基线检查仍是「与源文件的原始字节逐字节比」；
      还要保留一条「**仍然会被拒**」的用例与它的反证（例如骨键 64 字节块里没建模的那些位、
      `visible` 非 0/1 —— 票 23 登记的四类已知例外），用来证明**这条检查依然会红**。
- [ ] 求值结果一个 bit 都不许变（`tests/test_12_key_order.py`、所有 bake 金值必须仍绿）。

## 边界

- **拥有**：`src/io/**`、`src/core/scene.h`（**只许追加**）、`src/eval/collapse_operator.cpp`（仅当选了快照那条路）、
  `tests/**`（优先新建）、`.scratch/gui-motion-editing/issues/25-*.md`。
- **不许碰**：`src/cli/**`、`src/operators/**`、`src/bake/**`、`src/physics/**`、`src/report/**`、`src/gui/**`、
  `src/eval/internal_ik.*`、`cmake/**`、`tools/**`、`scripts/**`、`assets/**`、`profiles/**`、`docs/adr/**`、
  `tests/run_all.py`、`tests/ground_truth.py`。
