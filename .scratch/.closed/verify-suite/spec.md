# verify-suite：文档契约判据的住处 + 过期判据退役

**目标**（用户 2026-09-30）：

1. **退役过期判据**：清理第三方见证用的判据是一次性检查，做完即退休；
2. **文档契约判据搬家**：判 `docs/**`（与 `AGENTS.md`）说法的用例搬到 `docs/verify/`，**默认不在全量套件里跑**，
   不再与产品判据混在同一张红名单上。

**两张票**：

* `issues/01-retire-the-purge-judge.md` —— 退役 `tools/check_purged_summaries.py` + `tests/test_56b_purged_summaries_guard.py`；
* `issues/02-doc-verify-suite.md` —— 新建 `docs/verify/`（入口 + README）并把 5 处文档契约判据**切分**搬过去。

**本轮明确不动的（裁决与理由）**：

* `tests/test_60_sha256_single_implementation.py` / `tests/test_61_recorded_bytes_eol.py` 两对**保留**：60 是「收编完成后
  不许再长回去」的反分散守卫；61 压的是**活** pin（采集器字节身份 / `profiles/stable.json`→manifest / `licenses/**` 字节 /
  saba 配方逐字节相等）—— 退役它不是少一条一次性检查，而是让「活字节被改」没人喊；
* `src/io` 的文档钉（`tests/test_io_docs_pins.py`、`tests/test_io_vmd_curve_semantics.py::test_no_file_under_src_io_states_the_flipped_mapping`）
  **留在 `tests/**`**：它们钉的是 `src/**` 的 README/头文件 ↔ 代码，**有牙**（README 连写错两次就是它们抓的）；
* `scripts/mmd_oracle_collect.py:80` **不改**（那行名字属于采集器的字节身份 = 入库 provenance 的 `collector_sha256`）；
* `AGENTS.md` 里「指向契约」那几条**留在主套件**（那是 agent 入口机制，不是文档内容）；
* `docs/verify/*.py` **不加** `.gitattributes`：没有任何判据按字节记它们（搬过去的用例只读文本、不做摘要）。
