# 07b1: 场景三兄弟（add_model / delete_model / move_model）

**What to build:** 把"值里能有一份模型"这件事在新树上打通。它是后面一切的钥匙：world_diagnostics、set_frame/pick、ik_takeover、collapse_controllers、以及"带模型的工程往返"全都卡在"新层今天没有任何调用能把模型放进值里"。

**Blocked by:** 07a（装载器）

**Status:** ready-for-agent

- [ ] 三条注册，写面 `AnswerWith<EditData>`
- [ ] `add_model(path)`：解析 PMX（走派生存储的资产格）、造出模型值、追加到场景次序末尾
- [ ] `delete_model(model)`：按身份删（位置不是身份，名字不是身份）
- [ ] `move_model(identity, to)`：按身份挪位置（`to` 是场景次序里的整数位置）
- [ ] 器械：`new_project` → `add_model(.dsh/tda/miku.pmx)` → `row_model` 的行数变多 → `save_project` → `open_project` 身份逐字相同
- [ ] 旧树零改动

## Comments

三条都是纯的（只写编辑数据，不碰 `State`）——`add_model` 读盘解析资产，但答案只由参数与三份值决定，缓存只改代价。

`add_model` 的旧实现在 `src/session/app_session_edit.cpp` 一带（`add_a_model`），07a 的 `open_project` 已经在调它了——所以这一票多半是把 07a 里那段"读工程里的模型"抽出来，变成一条算子，再让装载器复用它。**别再抄第二份。**
