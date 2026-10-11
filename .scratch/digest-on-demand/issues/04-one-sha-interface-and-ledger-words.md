# 04: 收拢 sha256 包装，并让相位账与端口声明的措辞跟上

**What to build:** 散在七处的同形 sha256 包装收成**一个接口**（喂文本 / 字节 / float 序列 / u32 序列那几种切法）。相位账七格的 `meaning` 与端口文档里"含指纹"的措辞跟着代码改（一格一义），端口那一份生成的散文重跑一次。

**Blocked by:** 03

**Status:** landed

- [ ] 包装只剩一份接口；"sha256 只有一个实现"那条对账判据仍绿。
- [ ] 相位账每一格的措辞与代码实际做的事一致（`viewport_assembly` 那一格不再说"含指纹"）。
- [ ] 端口声明改了之后，生成的散文文档重跑一次并逐字核对；按相名取值的那几条判据全绿（**相名一个都不许动**）。
- [ ] 反证：改一处措辞而不同步生成物 ⇒ 那条"声明与文档一致"的判据必须红。

## Comments

- 落地：分支 `feat/dod-04-one-sha-interface-and-ledger-words`（`5fe6e92`，rebase 后 `ccc3dab`），已 fast-forward 进 main。
- 收拢落点 `src/report/digest.{h,cpp}`（四种切法 + `DigestBuilder`）：那 7 处同形包装收完之后同一条 grep **零命中**；算法仍只有 `src/report/sha256.cpp`（`0x6a09e667` 在 src/ 里只剩一处）。
- 相位账：`phase_ledger.h` 逐格注释与端口声明散文跟代码走（装配那一格不再说"含指纹"）；**相名逐字未动**；按名取值的判据全绿。
- 复核（tech lead，自己跑的）：`mise run build` 后用**新二进制**的出口重渲 `PYTHON-API.md` / `CONTROL-PORT.md`，两个渲染器判据都是空表（`api_doc_problems=[]` / `control_port_doc_problems=[]`）；相名与 `phase_ledger.cpp` 的 `kPhaseNames` 逐字对上；`test_102` / `test_104` / `test_107` / `test_121` 34/34 绿（`build/test-results/20261011T141018Z-pattern-j8.txt`）。
- 收账项 D 做了：`timeline_panel.h` 的 `Report::edit_sha256` → `edit_identity`（`TimelineFrameSample::edit_identity` 与 dump 那一格未动）。
- 它点名的两笔欠账已立票：`09-the-word-fingerprint-means-two-things.md`、`10-fixtures-keeps-a-second-sha256.md`（都 `Status: open`，本次 feature 不做）。
