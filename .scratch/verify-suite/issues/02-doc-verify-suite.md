# 02: 文档契约判据搬到 `docs/verify/`（默认不进全量）

**What to build:** 把判**文档说法**的用例从 `tests/**` 里**切分**出来，搬到 `docs/verify/`，给一个显式入口，
让它们**默认不在全量套件里跑**；判产品的断言留在原处。

**Status:** 已实施（计数与逐条反证见 Comments）

- [x] 新目录 `docs/verify/`：`run_all.py`（显式入口 + `[DOC-VERIFY]` 计数）+ `doc_support.py`（`ROOT` / 读文本的唯一实现）+ `README.md`
- [x] 5 处判据**切分**搬走（**不整文件搬**）：`test_02_discipline_docs.py` 的契约正文 5 条 + `TheRegenerableInputsAreRecordedTest` 4 条、
      `test_02_dsh_root.py::TheAddressingOrderIsWrittenDownTest` 3 条、`test_28_gui_screenshot.py` 的文档那 1 条、
      `test_11_cli_closure.py` 的配方文档那半（脚本位置那半留在原处）
- [x] 留在 `tests/**` 的：`AGENTS.md` 入口钉（1 条，那是 agent 入口机制不是文档内容）、机制判据 4 条、
      `test_02_dsh_root.py` 的 19 条行为判据、`test_28_gui_screenshot.py` 的 `--help` 契约（18 条里含它）、`test_11_cli_closure.py` 的 17 条
- [x] 安全网：`tests/test_doc_verify_manifest.py`（2 条）—— 只判入口在、模块/用例数没少、README 写着入口与 0-skip 基线
- [x] ★ 加牙 ★：`docs/verify/test_doc_qt_gui_screenshot.py` 的默认尺寸从**唯一来源** `src/gui/screenshot.h` 的
      `kDefaultScreenshotWidth/Height` 读出来与文档对账（原来只钉字面量 `1280x800`，与测试里那份写死值是**同一份**东西）
- [x] 指路跟着改：`docs/build/qt-gui.md`（计数 19→18 + §12.5 指路）、`docs/agents/dsh-layout.md:82,154`（去易漂的行号）、
      `docs/build/fk-ik-edit-pipeline.md`、`AGENTS.md`（入口）、`docs/agents/test-disciplines.md`（新条目：住处 / 入口 / 纪律）
- [x] ★ 关键反证 ★：**文档坏着的时候主套件仍绿**（`test_28_gui_screenshot.py` 18/18 OK）⇒「默认不在全量里跑」成立
- [x] 全量复跑：`Ran 1306 / OK / [SKIP-CENSUS] 0 条`

## 计数

| 面 | 搬前 | 搬后 |
|---|---|---|
| 全量套件（`tests/run_all.py`） | 1344 | **1306** |
| `docs/verify/`（`run_all.py --list`） | — | **5 个模块 / 16 条**（skip 0） |

拆账：1344 − 27（退役的 `test_56b`，见票 01）− 13（5+4+3+1 条搬进 `docs/verify/`）+ 2（安全网）= 1306；
`docs/verify/` 的 16 = 13（搬来的）+ 1（`fk-ik` 切下来的那半）+ 1（`qt-gui` 加牙的新测试）+ 1（契约里「判据住哪」那一节的新测试）。

## ★ 顺序为什么不能换（与票 01 的交叉点）★

判据面是**按路径**划的：`docs/**` 曾是「一律登记」的 D 面。所以**先删判据（票 01）、再搬家**；
否则 `docs/verify/*.py` 一落地就变「文档面」——`test_doc_vendor_refs_and_python_pin.py` 里那 5 个 40 位 vendor pin
会当场红，并诱导人去给 `docs/verify/**` 开登记（正是本轮要清掉的那套东西）。
反过来，`tools/check_sha256_implementations.py` 的扫描面是 `tools/ tests/ scripts/`：**不扫 `docs/verify/`** ⇒
`README.md` 里立了规矩：这里要用 sha256 就调 `tools/hashing.py`，不许自己写 `hashlib.sha256(`。

## Comments

# 文档契约判据（docs/verify/）逐模块的反证原始输出

## ① 契约词句（docs/agents/test-disciplines.md）
改坏：`docs/agents/test-disciplines.md`
**doc-verify（必须红）**：
```
[DOC-VERIFY] 模块 1 个 / 用例 6 条
[DOC-VERIFY] 用例 6 条 / 失败 1 / 出错 0 / 跳过 0
[DOC-VERIFY] 有失败（见上）
RC=1
```
**还原后（必须绿）**：
```
[DOC-VERIFY] 用例 6 条 / 失败 0 / 出错 0 / 跳过 0
[DOC-VERIFY] OK
```

## ② 取回配方（THIRD_PARTY_NOTICES）
改坏：`THIRD_PARTY_NOTICES`
**doc-verify（必须红）**：
```
[DOC-VERIFY] 模块 1 个 / 用例 4 条
[DOC-VERIFY] 用例 4 条 / 失败 1 / 出错 0 / 跳过 0
[DOC-VERIFY] 有失败（见上）
RC=1
```
**还原后（必须绿）**：
```
[DOC-VERIFY] 用例 4 条 / 失败 0 / 出错 0 / 跳过 0
[DOC-VERIFY] OK
```

## ③ 寻址顺序的「为什么」（docs/agents/dsh-layout.md）
改坏：`docs/agents/dsh-layout.md`
**doc-verify（必须红）**：
```
[DOC-VERIFY] 模块 1 个 / 用例 3 条
[DOC-VERIFY] 用例 3 条 / 失败 1 / 出错 0 / 跳过 0
[DOC-VERIFY] 有失败（见上）
RC=1
```
**还原后（必须绿）**：
```
[DOC-VERIFY] 用例 3 条 / 失败 0 / 出错 0 / 跳过 0
[DOC-VERIFY] OK
```

## ④a 截图那节的口径（docs/build/qt-gui.md：删掉全部 3 处「基线 PNG」）
改坏：`docs/build/qt-gui.md`
**doc-verify（必须红）**：
```
[DOC-VERIFY] 模块 1 个 / 用例 2 条
[DOC-VERIFY] 用例 2 条 / 失败 1 / 出错 0 / 跳过 0
[DOC-VERIFY] 有失败（见上）
RC=1
```
**同一时刻主套件（必须仍绿）**：
```
[OK] 18 个用例全部通过
```
**还原后（必须绿）**：
```
[DOC-VERIFY] 用例 2 条 / 失败 0 / 出错 0 / 跳过 0
[DOC-VERIFY] OK
```

## ⑤ 配方文档的命令串（docs/build/fk-ik-edit-pipeline.md）
改坏：`docs/build/fk-ik-edit-pipeline.md`
**doc-verify（必须红）**：
```
[DOC-VERIFY] 模块 1 个 / 用例 1 条
[DOC-VERIFY] 用例 1 条 / 失败 1 / 出错 0 / 跳过 0
[DOC-VERIFY] 有失败（见上）
RC=1
```
**还原后（必须绿）**：
```
[DOC-VERIFY] 用例 1 条 / 失败 0 / 出错 0 / 跳过 0
[DOC-VERIFY] OK
```

## ④b ★ 加牙 ★：`src/gui/screenshot.h` 的 `kDefaultScreenshotWidth = 1280` → `1024`（文档没跟着改）
**doc-verify（必须红）**：
```
[DOC-VERIFY] 模块 1 个 / 用例 2 条
[DOC-VERIFY] 用例 2 条 / 失败 2 / 出错 0 / 跳过 0
[DOC-VERIFY] 有失败（见上）
RC=1
```
**还原后（字节与 mtime 都还原；必须绿）**：
```
[DOC-VERIFY] 用例 2 条 / 失败 0 / 出错 0 / 跳过 0
[DOC-VERIFY] OK
```

## ★ 一次空反证（记下来）★
第一版 ② / ⑤ 把 `fetch_vendor_refs.bat` 改成 `fetch_vendor_refs.bat.old`、`mmdm -b --python` 改成 `mmdm -b --python-old` —— 判据是 `assertIn`，**子串还在** ⇒ 两条都假绿。
改成真正去掉子串（`fetch_vendor_refs_bat` / `mmdm-b-python`）之后才红。与 `docs/agents/test-disciplines.md` 的「反证必须证明它真的改了被测行为」同一条教训。

**另外**：`docs/verify/README.md` 逐条写着这 5 个模块的反证靶子；`tests/test_doc_verify_manifest.py` 的下限
（`MIN_MODULES=5` / `MIN_TESTS=16`）把「少了一个模块 / 少了一条用例」变成主套件里的红 —— 这是「默认不跑」
与「悄悄消失」唯一的区别。
