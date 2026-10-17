# 01 `.dsh/ground` 那半个解析器删掉：能改指的改指到仓库内那份，改不了的删掉

## 为什么

采集现场（`.dsh/ground/collect*`）是**入库后就该清掉的过时现场** —— 判据自己就这么写着：
现场不在时它们打印 `[INFO] ... => only the in-repo chain is cross-checked **(this is exactly the dependency the archiving removes)**`。
现场已经清掉（`.dsh/ground` 整个消失）。后果：**8 条用例现在 skipped**（它们的材料取自现场）。

## 要做的

1. `tests/ground_truth.py` 删掉**现场那一半**：`GROUND_DIR_ENV`、`GroundSite`、`GroundTruthUnavailable`、
   `GroundTruthBroken`、`site()`、`require()`、`expected_path()`、`_expected_root()`、`candidates()`、
   `legacy_ground_dir()`、`available()`、`main()`。
   **必须留下**真资产那一半（`miku_path` / `require_miku` / `miku_override` / `miku_candidates` /
   `lamb_path` / `lamb_override` / `lamb_candidates` / `RequiredAssetMissing` / `dsh_dir`）——
   全仓找 `miku.pmx` / `lamb-long.vmd` 都走它，删了会红一大片。
2. 找出**所有读过现场**的测试：`grep -rn 'ground_truth\.\(require\|site\|expected_path\|available\)\|\.dsh/ground\|ground_out_dir\|collected_dir\|GROUND_DIR' tests/`，
   先跑一遍快档拿到那份 **skipped 名单**（`build/test-tmp/` 里的 result 文件里有逐条理由）——那 8 条是下限，不是全集。
3. 对每一条：
   - **能改指的改指**：材料在仓库里已经有一份（`assets/oracle/**` 是逐字节入库的，入库判据已证明它 == 现场），
     就把取材从现场改成仓库内那份；判据的牙齿一根不许松（原来比什么，现在还比什么，只是换了个路径）。
   - **改不了的删掉**：材料在仓库里真的没有对应物（例如「仓库那份 == 现场那份」这种**比对本身**，
     现场不存在了就永远没有材料）⇒ 删掉那条用例，并在提交信息里写清为什么它**不可能**被改指。
   **不许**留成「现场不在就跳过」的形状 —— 那是把死判据留在树里。
4. `tests/run_all_collect.py`：只改**你自己动过的那几个模块**的条目（用例数、必要时那段说明）。别人的条目一个字不许碰。
5. 收尾：快档 **0 skipped**（改指的跑起来了、删掉的从计数里消失）；被删用例的模块自己单独再跑一遍确认没有连带。

## 边界

- 不许为了让红变绿去改判据的语义；判据的形状变了必须是因为**取材对象变了**，并且要在提交信息里说清。
- 不碰 `src/`（这一票只动测试与那个解析器）。
- 不许把 `tests/ground_truth.py` 整个删掉。

## 报告里要有

逐条列出：哪些用例改指了（原来读哪个路径、现在读哪个）、哪些删了（为什么不可能改指）、快档前后计数。
