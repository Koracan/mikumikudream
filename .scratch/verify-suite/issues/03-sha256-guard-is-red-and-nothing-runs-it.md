# 03: 「只有一份 sha256 实现」那条守卫在真树上一直是红的，而没有任何判据跑它

**What to build:** 让「这条守卫今天绿不绿」有一个判据能回答；顺带处置真树上那 11 处未登记的裸实现。

**Status:** ready-for-agent

- [ ] 先记录一次真树上的现状（现在是红 11 条，逐条点名）

## 事实（2026-10-02 集成 physics-preroll 时发现）

- `tools/check_sha256_implementations.py` 对真树判 **11 条红**（全部是 [A] 未登记的裸实现）：
  `tests/test_60_file_actions.py:78`、`tests/test_61_recorded_bytes_eol.py:153`、`:154`、
  `tests/test_62_viewport_timeline_binding.py:31`、`tests/test_63_export_baked_vmd.py:501`、`:534`、
  `tests/test_64_window_input_parity.py:235`、`tests/test_65_physics_in_the_window.py:112`、
  `tests/test_66_viewport_navigation.py:201`、`tests/test_67_help_is_visible.py:88`、
  `tests/test_70_atomic_bake_products.py:85`。
- **`tests/test_60_sha256_single_implementation.py` 不判真树**：它把 `ALWAYS_ALLOWED` + `EXEMPTIONS` 里那几个文件复制到临时目录，只对那份**副本**跑守卫（用例自己的话：「干净副本就应该绿（前提不成立）」），然后注入故障证明守卫会红。它验的是**守卫的逻辑**，真树的裁决**没有任何判据在跑**。
- 于是这条守卫从写下那天起就在红、没人看见；而它的 `EXEMPTIONS` 表还带着「允许几处」的**双向**判据 —— 那张表登记的那几处之外还长着 11 处，而它本来正是用来挡这件事的。

## 要做

两条路，选一条并在票面说清为什么：

1. **收编**：11 处改用 `tools/hashing.py`（`sha256_file` / `sha256_bytes`），然后**把真树的裁决接进套件**（否则它会再次漂红）。接法注意本 feature 的 spec 那条：判 `docs/**` 的文档契约用例搬去 `docs/verify/`、默认不在全量套件里跑 —— 这条守卫判的是**代码面**而不是文档面，所以它该进套件，但「进哪一档、算不算产品判据」要写明。
2. **退役**：如果这条不变量不再值得守，按 `issues/01` 的先例把守卫与它的判据一起退役，并说明为什么。

不管走哪条，**都要有一条判据能回答「这条守卫今天绿不绿」** —— 现在没有任何一条能回答，这才是本票的病根（`issues/01` 的原话：判据放 `tools/` 没人跑就是原始病根）。

## Comments

### 2026-10-02 集成时顺手做掉的一处

`tests/test_75_preroll.py:118` 原本也自带一份 `sha256_of`，已改用 `tools/hashing.py`（tech lead 集成 `physics-preroll` 时改；`test_75` 复跑 18/0/0，守卫从 12 条红降到 11 条）。所以原来那 12 条里属于 `physics-preroll` 的那一条不留给本票；剩下 11 条全部**先于**该特性存在。
