# 01: 拖动产出的是键空间的数

**What to build:** 拖动骨骼时，骨永远朝用户看见的方向走。手柄仍然是世界轴（或者显式点名的父骨轴），但一次拖拽收尾时把世界空间的增量换算成键空间的数，再交给候选姿态与落笔那一路；旋转按同一个四元数共轭。模型面朝后、父骨被转过 90°，都不再让方向反号。坐标系那一格从此只决定手柄画在哪三根轴上，不再承担"除一次父骨旋转"的职责。新增一条决定记录说明换算为什么不在写回缝里，并更新决定索引摘要。

**Blocked by:** None (can start immediately)

**Status:** resolved

- [x] 模型实例转 180° 之后，拖世界 +X 的手柄：骨的世界位置沿 +X 走，而键里那一格是负的
- [x] 父骨被转过 90° 时同理：骨的走向与手柄方向一致，键里的数按父骨的世界旋转换算
- [x] 绕世界轴拖旋转手柄：骨绕的确实是世界那根轴，键里的四元数按父骨世界旋转共轭
- [x] 根骨（没有父骨）也走同一条换算，父链取模型实例的变换
- [x] 显式点名父骨轴的那条脚本路径（局部手柄）拖同样的像素后骨的世界位移不变——说明换算没有叠加两次
- [x] 拖动期间的画面跟的就是换算之后的姿态（候选姿态里装的是键空间的数），松手前后画面不跳
- [x] 换算只有一处：两种手柄、指针拖拽与 G / R 模态走的是同一份算术
- [x] 新增一条决定记录（换算的位置与被否掉的两个替代），索引摘要加一句

## Comments

改的是：`src/session/gizmo.{h,cpp}`（拖拽收尾产出世界空间的那一个增量；换算收进 `gizmo_key_space` 一处）、
`src/session/gizmo_session.{h,ops.cpp}`（按下那一刻记下父骨的世界旋转；`move()` 调那一次换算，且在候选姿态
之前）、`docs/adr/0060-*.md` 新立、`docs/adr/summary.md` 加一句、`tests/test_200_*.py` 新模块、
`tests/window_ledger.py` 加它的两笔预算与理由。

窄跑（每一条都先 `mise run build`）：

- `mise run test --pattern 'test_200*' --no-build -j 6` → 先红（见下）→ 绿：`counts: cases=8 passed=8 failed=0 errored=0 skipped=0 unknown=0 => green`。
- 既有判据没有一条按设计变红，相关的这几条都绿：`test_19_*` 12/12、`test_38_*` 2/2、`test_33_*` 15/15、
  `test_17_*` 9/9、`test_16_*` 11/11、`test_18_*` 11/11、`test_40_ik_grab_gui*` 10/10、`test_192_*` 8/8、
  `test_160_*` 4/4、`test_64_*` 11/11、`test_61_*` 12/12、`test_184_*` 11/11、`test_113_*` 2/2、
  `test_71_comments*` 2/2、`test_157_*` 4/4、`test_159_*`（源码树格式化）5/5、`test_77_audit_text` 1/1。

先红的那一次（真注入，坏法在产品侧）：把 `move()` 那一次换算的第二个实参换成"只有 local 手柄才用父骨旋转、
world 手柄用恒等"——也就是改之前那份算术（局部那一支自己除一次、世界那一支一次都没除）。重构建后同一份
判据 5 条红，原样要点：

```
FAIL test_A: AssertionError: -3.014428558 not greater than 0.1 : the bone did not move along the handle:
  world x -0.300000012 -> -3.31442857      (骨朝反方向跑，正是票里那句话)
FAIL test_B: AssertionError: -3.55e-07 not greater than 0.0 : the bone did not move along the handle
FAIL test_C: AssertionError: the local handle moved the bone somewhere else on the same pixels (axis 0):
  3.0144286719999998 != -3.014428558      (换算叠加了两次)
FAIL test_F: AssertionError: the key's quaternion is not the world axis taken back into the parent's frame:
  -0.772458911 != 0.7724588142113945
FAIL test_G: AssertionError: 3.01442862 not less than 0.0 (the correct arm's key x is not negative)
```

把那一行还原、重构建之后 8/8 绿。绿的读数要点（`[t200]` 行，父骨 = `支点` 被 `setkey` 转过）：

```
A: parent turned half  -> world x +3.0144287, key x -3.01442862
B: parent turned a quarter -> world x +2.9790786, key z +2.97907829
C: local -3.01442862 / world -3.01442862 on the same pixels
D: grab -3.01442862 / drag -3.01442862        (G / R 模态与指针拖拽同一份算术)
E: root bone world x +3.008753656, key x +3.00875378
F: world x at -1.76540768 -> key [0.772458911, 0, 0, 0.6350649]  (expected [-sin(θ/2),0,0,cos(θ/2)])
G: flipped arm ok=False                        (反证臂：注入了翻轴的轴被拒绝，答不出同样的数)
H: held (3.80369568, 1.0, 0.0), landed (3.80369568, 1.0, 0.0)   (拖动期间与落笔之后同一份世界位置)
```

两处偏差，验收时要知道：

1. **模型实例那一条今天没有产品面走得到**：没有任何入口能把 gizmo 这条会话的实例变换摆成非恒等（
   `--instance_transform` 只在 `eval_probe` / `physics_probe` 上）。所以第一条与第四条判的是"父骨被转
   180°/90°"这条等价形式，根骨那条判的是"根骨不被当成特例"（实例恒等时键空间的数就等于世界位移）。
   我没有为它新开一条产品开关（那会多一条产品面），ADR-0060 的「后果」里写明了这一点。
2. **H 那一条拖的是 `支点`（bone 1）而不是 `棒`**：窗口那条路上物理是开的，`棒` 是被物理驱动的骨，
   落笔会被具名拒绝（那是另一条既有判据的射程）；H 判的是"候选姿态与键读的是同一处算出来的同一份数"，
   与哪根骨无关。
