# 文档契约判据（`docs/verify/`）

这里判的**不是产品行为**，而是**文档的说法**：`docs/agents/test-disciplines.md` 的契约词句与
「文档判据住哪」那一节、`docs/agents/dsh-layout.md` 的寻址顺序、`docs/build/vendor-refs.md` 与
`docs/build/python-pin.md` 的标识符、`docs/build/qt-gui.md` 的截图那节（含默认尺寸与代码常量对账）、
`docs/build/fk-ik-edit-pipeline.md` 的「怎么跑」。

## 为什么单独一处、且默认不跑

* 它们和产品判据混在一起时，「改一句文档」与「改一处行为」会出现在同一张红名单上；
* 反过来，改产品不该被文档措辞绊住 ⇒ 它们**不在** `tests/run_all.py` 的 glob（`tests/test_*.py`）里，
  `tools/test.bat` / 全量套件**默认不跑**它们；
* 但「没人跑」与「文件被删了」长得一模一样 ⇒ 主套件里留了 `tests/test_doc_verify_manifest.py`：
  它只判**入口在、模块与用例数没少、这份 README 写着 0-skip 基线**（不判任何文档内容）。

## 怎么跑

    <python> docs/verify/run_all.py                     # 全跑（rc=0 绿 / 1 有失败或出错 / 2 环境或参数错）
    <python> docs/verify/run_all.py --list              # 逐模块列用例数（证据）
    <python> docs/verify/run_all.py --pattern "test_doc_qt_gui*.py"
    <python> docs/verify/run_all.py --root <另一棵树>    # 反证：拷一份 + 把文档改坏

**什么时候必须跑**：改过 `docs/**` 或 `AGENTS.md` 之后（`AGENTS.md` 里点到了这个入口）。

## 基线

* **跳过 0 条、也不该有 skip**：判的都是仓库里的文本，全在盘上（真出现 skip 会在 `[DOC-VERIFY]` 里逐条打印理由）；
* 当前：**5 个模块 / 16 条用例**（`--list` 现算；数目变了要同时改 `tests/test_doc_verify_manifest.py` 的下限）。

## 纪律：搬过来的每一条都还带「会失败的路径」

`docs/agents/test-disciplines.md` 第 1 条对这里的判据同样有效：**改掉它钉的那个词 / 那一行 ⇒ 必须红并点名**。
逐条的反证靶子：

| 模块 | 它钉什么 | 怎么让它红（反证靶子） |
|---|---|---|
| `test_doc_test_disciplines.py`（6） | 契约里两条规矩的 16 个词、跳过边界、skip 基线，以及「文档判据住哪」那一节 | 从契约里删掉 `自证不算证据` 或 `取回命令` ⇒ 红 |
| `test_doc_vendor_refs_and_python_pin.py`（4） | `vendor-refs.md` / `python-pin.md` / `THIRD_PARTY_NOTICES` / 四份 `third_party/*/README.md` 的取回与校验标识符 | 把 `fetch_vendor_refs.bat` 从通报里删掉 ⇒ 红 |
| `test_doc_dsh_layout_addressing.py`（3） | `dsh-layout.md` 的「寻址顺序」：5 个 `$MMDM_*`、4 个子路径、`<主检出>` 必须写在 `<anchor>` 之前 | 把两段顺序对调 ⇒ 红 |
| `test_doc_qt_gui_screenshot.py`（2） | 截图那节的词句 **+ 默认尺寸与 `src/gui/screenshot.h` 的常量对账** | 把代码里的默认宽度改掉、文档不跟着改 ⇒ 红 |
| `test_doc_fk_ik_edit_pipeline.py`（1） | 配方文档点名脚本 / `.bat` / `--out-dir` / 真正的命令串 | 删掉文档里的 `mmdm -b --python` ⇒ 红 |

## 给下一个往这里加判据的人

* **只搬「文档说了什么」这一类**；产品断言留在 `tests/**`（同一个用例里两种都有时要**切**，不要整文件搬）；
* 读仓库文件一律走 `doc_support.read(...)` / `doc_support.ROOT`（不许自己推层级，也不许 `from doc_support import ROOT`）；
* 摘要只有一份实现：要用 sha256 就用 `tools/hashing.py`（不要在这里写 `hashlib.sha256(`）；
* 新文件**不加** `.gitattributes`：这里没有任何判据按字节记账（只读文本、判内容）。
