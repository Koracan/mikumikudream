# 03: 算子点名它要动的那一份

**What to build:** 每一个碰模型的算子都能点名它要动的那一份，用的是模型身份而不是下标；省略点名就落在当前模型上。越界与不认识的身份按名拒绝并点名那个身份。两个"用下标当缺省"的哨兵随之消失。

**Blocked by:** 00, 02

**Status:** resolved

- [x] 省略点名 = 当前模型；给一个身份 = 那一份；给一个不存在的身份 = 按名拒绝并点名它
- [x] 交互上下文与操作里那两个用下标当缺省的哨兵不再存在
- [x] 身份解析成下标只在一处（`src/session/model_address.cpp` 的 `resolve_model_address`），算子内部拿到的仍是下标
- [x] 两份模型的场景里对第二份提一个骨、姿态或控制器的问题，答案说得出是哪一份

## 今天的样子

交互上下文里有一个"活动模型"下标，由一个统一的入口从当前模型那一格灌进去；操作里另有一个"下标 -1 就是当前模型"的哨兵。此外还有几处直接把它写成 0——探测与编辑算子各自写死的第 0 份，于是"点名"这条路在这些地方根本不存在。

## 判不了什么

不判哪些算子必须点名：可选性是这一批的决定（当前模型是合法的选择格）。不判 api.json 的形状——那是重钉那一张。


## Comments

落地：main `3720646f`（分支提交 `7cccde29`，25 个文件、+534/−359）。

### 形状

- 新增 `src/session/model_address.{h,cpp}`：`ModelAddress`（这一格写没写 + 写了什么）、
  `resolve_model_address(...)`（名字 → 下标，**只这一处**）、`model_cell(...)`（答案里"动的是哪一份"：
  下标 + 身份 + 名字一起说）。
- 加了可选 `model`（身份，`#3` 那种形式）的算子：`select_bone`、`delete_model`、`move_model`（走同一处）、
  `controller_value`、`ik_graph`、`edit_morph`、`set_controller_value`、`set_key_curve`、`build_ik_graph`、
  `build_controllers`、`collapse_controllers`。答案都点名它动的是哪一份。
- 两个哨兵消失：`grep -rn 'long long model = -1' src/ tests/` 零命中；`grep -rn 'params.find("model")' src/session/`
  零命中（`src/eval`、`src/io` 那三处的 `model` 是"要读的那个 PMX 文件"，另一件事）。语义换成两处各管一件：
  `param_named`（这一格写没写）+ `resolve_model_address`（那个名字指向哪一份）。算子内部拿到的仍是下标。

### 原始读数（主控独立复核，`build/mmdm_gui.exe python --profile none --script`）

    两份模型，当前=#2（#1 是 pendulum，#2 是 collision-pair）
    select_bone(index=0, model=#2)  -> [OK] selected bone #0 '全ての親' of model 1 (identity #2, name '衝突対A')
    读数：instances=2 model_order=['#1','#2'] model_index=1 model_identity=#2 undo_depth=1（前后都不动）
    select_bone(index=0, model=#9)  -> [FAIL] select_bone: refusing: no model of this scene carries the identity #9
                                       (the scene holds 2 model instance(s): #1,#2); nothing was done
    select_bone(index=0, model=1)   -> [FAIL] refusing: '1' is not a model identity: a model is named the way the
                                       readings write it down (#3), and a position is not an identity
    select_bone(index=0)（省略）    -> [OK] … of model 1 (identity #2, name '衝突対A')  ← 落在当前模型上
    `#0`、空串同样按名拒绝并点名那个值；每一次拒绝之后 instances / model_index / undo_depth 一个都不动。

实施方另记：站着 `#1` 时点名 `#2` 写形态键，当前模型全程仍是 `#1`，存盘后逐段比
`segment#1 unchanged=True, segment#2 unchanged=False`，`undo_depth 0 -> 1`。

### 判据侧

十二个模块把"第 i 位"换成"此刻顺序格里那一位的身份"（`253/254/256/258/259/260/261/263/273/279/280/282`），
断言行数 23 删 / 23 加，判的还是"谁站在哪一份 / 拿走哪一份"。窄跑 197/197 绿（主控重跑同数）。

### 这一票没接回来的（各自理由，留给后续票）

- `edit_pose` / `keypose`：写的是"选择里那一根骨"，选择住在当前模型上，点名会变成"用 A 的骨下标改 B"。
- `select_row` / `select_key` / `delete_key`：点的是行身份，要带模型得让行身份自己带模型，是另一条轴。
- `pick`：一次视口像素的提问，没有可点的模型。
- `export_baked_vmd` / `evidence` / `digest`：烘焙与自证点名它们那一份，是票 08。
- `dump_bones` 的 `model`：headless 的文件 pin，另一件事。
- `src/eval` 里 execute 模式那三处 `ctx.active_model = 0`：按文件路径现造单模型场景，池不在那儿。
- 命名不齐：`move_model` 叫 `identity`，其余叫 `model`（都写 `#3` 形式）；统一属于票 10（发布面重钉）。

### 一条与本票无关、但顺手量到的红

`tests/test_71_comments_carry_no_ticket_or_doc_pointer` 在**基线 `ea7fc6f5` 上就是红的**（自检档）：
`AGENTS.md:17 hit '.scratch'` —— 那是本批开工时写进 `AGENTS.md` 的那句"顺序与出口见 spec"。
票 12 摘掉那句话时这条红自己会消失，不另立票。
