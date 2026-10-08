# `.dsh/` 的三类东西与「库能依赖谁」

库只能依赖 **(b)**；(a) 永不可依赖；**(c) 必须被消费**（入库，或把数字 / sha256 / 复现命令写进 ADR 或票面后删）。

## 0. 三类

| 类 | 例行 | 库可否依赖 | 缺失时 |
|---|---|---|---|
| (a) 一次性 | `.dsh/wt/**`、`.dsh/spike/**`、`.dsh/*.log`、主树 `build/**` | 不可以 | 无所谓 |
| (b) 第三方、不能入库 | `.dsh/tda/**`、`.dsh/lamb/**`、`.dsh/embed/**`、`.dsh/qt/**`、`.dsh/vendor/**` | 可以（唯一允许的外部依赖） | 见 §0.1 |
| (c) 入库前的缓冲 | `.dsh/ground/**`（`collect*/`、`oracle/`、第三方真值） | 不可以（缓冲只能被消费） | 无所谓（没有契约判它；树里也没有一条判据读它） |

## 0.1 (b) 缺失时：按「这份东西干什么用」分两条

- **判产品所需 / 协议要求 ⇒ 红 + 给取回途径，不许 skip**。实现：`tests/ground_truth.py` 的 `require_miku()` / `require_lamb()`（`RequiredAssetMissing`，是 `AssertionError` ⇒ 算失败，不进 `[SKIP-CENSUS]`）。两份：`.dsh/tda/miku.pmx`、`.dsh/lamb/lamb-long.vmd`。红的话里同时带：下载入口与密码所在的视频、全部候选（按查找顺序标存在 / 不存在）、为什么不 skip。显式覆盖权威：`$MMDM_TDA_MIKU` / `$MMDM_TDA_DIR` / `$MMDM_LAMB_FILE` / `$MMDM_LAMB_DIR` 指错 ⇒ 红，不回落。
- **工具链 / 交叉验证参照源 ⇒ 响亮 skip**（`.dsh/qt/**`、`.dsh/vendor/**`、`.dsh/embed/**`）：reason 带「缺哪一份（具体到文件 / 目录）+ 全部候选路径（按查找顺序标存在 / 不存在）+ 取回命令」，由 `[SKIP-CENSUS]` 逐条打印；干净克隆 / 没装 Qt 算绿。唯一实现 `tools/vendor_refs.py`：不在盘上又没人显式指定 ⇒ `VendorRefUnavailable`（SkipTest）；`$MMDM_VENDOR_DIR` 显式指了却不在 / 类型不对 ⇒ `VendorRefBroken`（红）。
- **派生纪律**：从「再配布不可」的 (b) 资产派生的动作 / 切片同样不可入库，只能留在 `.dsh/` 下或摘要化后删。
- 「响亮 skip」的前提：判产品对不对的结论不许只靠参照源 —— 参照源不在时产品自身的判据必须仍真跑；只靠 (b)+(c) 的跟踪用例写成 ADR / 票面证据。
- lamb 是「动作文件级」标准件，不是「能驱动 miku 的动作」；读侧会报 `vmd.bone_tracks_not_in_model` 与 `vmd.target_model_name_mismatch`。

## 0.2 寻址顺序（唯一实现 `tools/dsh_root.py`）

`.dsh/{tda,lamb,vendor,qt,ground}/**` 的寻址只有 `candidates(sub)` / `dsh_root(sub)` 一份实现，消费者全部改用它（`tests/ground_truth.py`、`tools/vendor_refs.py`、`tools/verify_qt.py`、`test_13` / `test_28`）；不许自己拼祖先链。

1. 显式覆盖（最高、权威）：`$MMDM_TDA_MIKU` / `$MMDM_TDA_DIR` / `$MMDM_VENDOR_DIR` / `$MMDM_QT_ROOT` / `$MMDM_GROUND_DIR` / `$MMDM_LAMB_FILE` / `$MMDM_LAMB_DIR` —— 指定了只看它，不在 = 环境坏了（miku / lamb 红，其他响亮 skip），不回落；`$MMDM_GROUND_DIR` 的实现留着，但没有定位器消费者（只有 `tests/test_02_dsh_root.py` 判这条覆盖本身）。
2. `<主检出>/.dsh/`（第一自动候选）：`<git-common-dir>/..` + `/.dsh/{tda,lamb,vendor,qt/<版本>/<arch>,ground}`；没有 git / 不是仓库 ⇒ 这条不存在（不抛异常）。
3. `<anchor>/.dsh/<子路径>`：anchor = 本测试树的仓库根 / 工作树根。
4. 祖先链：从 anchor 往上逐级找 `<p>/.dsh/<子路径>`，上限 `dsh_root.ANCESTOR_LOOKUPS = 6`。

测试缝：`main_checkout()` / `git_main_checkout()` 可传参（`runner=` 注入）；另有仅供测试的 `$MMDM_DSH_ROOT=<目录>`（只替换第 2 步，不参与红 / skip 判定）。会失败的路径见 `tests/test_02_dsh_root.py`。

## 1. (c) 能入库 / 不能入库

- 自造样机派生的真值 ⇒ 可入库（此后换机器不再需要 `.dsh/`）。
- 第三方模型 / 动作派生的真值 ⇒ 只能留在仓库外（ADR-0005），永远不能变成依赖；出路 = 摘要化后删。
- 我们自己手工产出的文件 ⇒ 放 `assets/mmd-authored/`；不许放 `assets/fixtures/`（生成物目录，`tests/test_02_fixtures.py` 断言整树相等）。

## 2. 例外

- 主树 `build/**` 属 (a)，但陈旧守卫依赖主树 `build/*.exe`（守卫的职责正是发现它旧了）。
- (a) 的清理入口是 `mise run clean`（`mise-tasks/clean.py`，默认只打印计划）：白名单之外全删。表里除了上面那六类资源，
  还有 `.dsh/wt`、`.dsh/skills`、`.dsh/tmp/bow.vmd`（没有下载源的一次性现场），以及 `build/` 的构建状态与产物、
  便携包（`dist`、`portable-build`）与运行期数据（`config` `projects` `cache`）。
- (c) 现在没有契约消费者，树里也没有一条判据读它：`tests/test_58_real_mmd_attribution.py` 那条现场比对已随现场一起删掉（它要的真值不可入库）。
- `.dsh/` 里现在有什么：看盘（`ls .dsh`）；取回命令与 pin 见 `docs/build/vendor-refs.md`。
