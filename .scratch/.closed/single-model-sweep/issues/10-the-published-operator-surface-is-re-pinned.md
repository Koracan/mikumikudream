# 10: 发布出去的算子面重钉

**What to build:** api.json、由声明表生成的文档、mcp 描述、i18n 名字、能力表与窗口探针，与新面逐格一致：没有已消失的入口，新的两道门与点名参数都在。

**Blocked by:** 00, 06, 07, 08

**Status:** resolved

- [x] api.json 与由声明表生成的文档与新面一致（schema 从 `mmdm.api/17` 进到 `/18`）
- [x] mcp 那一份描述与新的门、新的点名参数一致
- [x] i18n 里指向已消失那一行的名字退场，新增的两道门有名字（两道门在窗口里没有行，所以没有 catalog 键，理由见下）
- [x] 能力表与窗口探针里没有指向已消失算子的一行（顺带把两段说"重建会话"的旧散文改成今天的事实）
- [x] 反证：把已消失的入口加回声明表，重钉的那条判据必红

## 今天的样子

算子面是从声明表生成并钉死的：api.json 与文档由同一张表长出来，mcp 与能力表各自有一份描述指向具体的算子行。删一个算子要重钉四处，这就是为什么它排在这一批的最后。

## 判不了什么

不改名（见射程之外）。mcp 的协议形状不变。


## Comments

落地：main `d17f2296`（分支提交 `b4e7de3b`，6 个文件、+47/−32）。

### 钉了什么

- `src/cli/api_json.cpp`：schema `mmdm.api/17` → **`/18`**，并写清为什么（这个出口少了 `open_model`、多出两道镜头轨的门、
  十几个算子多出一格点名参数、`evidence` 多出六格；按 `/17` 出来的读者会去叫一个已经不存在的算子）。主控接受这一跳。
- `src/session/session_decls.cpp`：`open_motion` 的摘要改成"骨与形态键落到**当前模型**，文件里的镜头键被留下并计数，
  镜头轨有自己的门 `open_camera`"；`toggle_physics` 从"REBUILD the session"改成"IN PLACE，模型/动作/身份/顺序/撤销栈/
  选择/游标都不动"。
- `src/gui/capability_table.cpp` 四行改成今天的事实（`import_model` 是追加、不再开一份会话；`open_motion` 落在当前模型；
  `export_baked_vmd` 点名当前模型且产物里没有镜头键；`view.physics_toggle` 就地换）。
- `src/gui/param_groups.cpp`：探针的 `--motion` 帮助不再说"文件里的镜头轨也是会话的镜头来源"。
- `i18n/catalog.tsv` 七对 en/zh 改成今天的事实；两道新门**没有** catalog 键：窗口里没有它们的行（`app_actions()` 没有镜头 .vmd
  那一行，因此没有触发名、也没有能力行），它们的名字住在声明表 → api.json / `--help` / mcp，一条没人读的
  `action_tip.*` 只是没有读者的文字。
- `tools/api_doc_prose.md`：答案那一段改成"产物属于这次请求点名的那一份模型"，并点名 `evidence` 答案里那几格。

### 验收读数（实施方原始输出，主控复核了合并后的判据）

    重新生成：mise run api-internal / mmdm_gui --api-json / 四个渲染器
    rendered: schema=mmdm.api/18 operators=103
    api.json / PYTHON-API.md / SKILL.md: open_model=0 open_camera=3 export_camera=3
    PYTHON-API-INTERNAL.md / CONTROL-PORT.md: 两道门都不在里面（内部与线协议各自只列自己那一半，合规）
    --help: open_model=0 open_camera=3 export_camera=3
    grid: open_camera / export_camera visible、ways=[invoke]、requires_context=[window, session]、params=[path text required]；
          import_model context=[window, session]（原来是 window only）；move_model 那格仍叫 identity，其余仍叫 model；
          model 是 text/optional，十二行都在。
    六格新答案（从产品跑出来，不是读源码）：{"evidence_bone_keys": 0, "evidence_bones": 4, "evidence_camera_keys": 0,
          "evidence_model": 0, "evidence_model_identity": "#1", "evidence_morph_keys": 0}
    反证：把 `open_model` 那一行加回声明表 → src/ grep 2、`--help` 2、`--api-json` 2、`mmdm open_model` rc=3、
          api.json 与 PYTHON-API.md 各 2 处；还原后回到 0/0/0。

### 主控在合并时补的两处（同一处事实不许两份）

- `tests/api_json_support.py` 的 `API_SCHEMA` 与 `tests/test_180_the_batch_is_reconciled.py` 的 `DELIVERED_API_SCHEMA`
  跟着进到 `mmdm.api/18`；`test_180` 那段说明改成这一批的事实（原来写的是上一批的四个算子与三格读数）。
- `tests/test_148_the_session_actions_are_the_library_private.py` 的库外编译探针里 `session_.evidence();` 改成
  `session_.evidence(0);`（票 08 之后 `evidence` 要一个模型下标）。
- 合并后复核 `test_84|180|182|123|124|132|102|148|98|199`：`cases=73 passed=72 failed=1`，唯一的红是
  `test_98_mcp_can_act` 里那一条仍点名 `open_model` 的脚本（归票 09）。

### 判不了什么

不改名（`move_model` 那格仍叫 `identity`，其余叫 `model`）；mcp 的协议形状不变。
