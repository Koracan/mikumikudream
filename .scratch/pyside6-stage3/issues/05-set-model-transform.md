# 05: 一条写模型变换的算子

**What to build:** `set_model_transform(identity, translation, rotation)`：把场景里一个模型实例的平移与旋转写成给定值，只写文档、数字必须有限、答案带上落地的变换；它自己不推历史，撤销步由包住它的作用域决定；身份不存在时按名字拒绝。这条补上"会话能存、工程文件能写、门上没有"的缺口，也是多模型 `.pmm` 导入的前提。

**Blocked by:** None (can start immediately)

**Status:** done

- [x] 不建窗口跑脚本：加一个模型、写变换、存工程，工程文件里的 `transform` 是写进去的值
- [x] 读回那个工程，变换还在
- [x] 非有限数字被拒，什么都没写
- [x] 不存在的身份被按名字拒
- [x] 同一段脚本作用域里连写两次变换，撤销一步回到这段作用域之前（撤销步与作用域对应，不是每次调用一步）
- [x] `--api-json` 里有它、摘要与参数齐；`MMDM_API_VERSION` 加一；包内文档渲染出这一节

## 落地

- 提交：本条提交（分支 `stage3/05-transform`，父提交 `7a500b92`）；rebase 之后带进算子与判据的那一条是 `7a500b92`，它的父提交是 `92dc5d8e`。
- 纯写门：`src/session/edit_data_write.h` 的 `ModelTransformWrite{model, transform}` 与 `write_a_model_transform`。它只换静态那一半，新的 `ModelValue` 由 `(model_identity, StaticValue(transform), motion, record)` 拼回，所以模型号、动作与那条记录（连它带的未知成员）原样留着；唯一能拒的是位置指向不存在的模型，那时原值原样交回并给一句理由。
- 算子：`src/operators/scene_family.cpp`，与 `move_model` 同族。身份走 `model_a_call_names` 的 `written=true` 那一支，所以裸位置被按"不是身份"拒；七个数按落进 `InstanceTransform` 的那个 `float` 逐个 `std::isfinite`（`1e300` 这类转 float 成 Inf 的也一并拒掉）。成功时只调一次 `a_model_transform_written`，答案的 data 读的是落地之后那一格，不是入参。
- 撤销：编辑算子只写文档，自己不推 history；检查点是宿主在作用域收尾时推的那一次（`CheckpointOnClose`），它压的值是这一段作用域落地的那个文档。所以一段作用域里连写两次也只压一格，撤销一步回到这段作用域之前，而不是回到第一次写。摘要里写的就是这句。
- 答案 data 三格：`identity`、`translation`（3 个数）、`rotation`（4 个数），由 `declares_data` 声明，包内文档那一行由它渲染。
- `MMDM_API_VERSION`：25 → 26（05 与 06 合起来这一次加一，06 不再加）。
- 判据：新增 `tests/test_118_the_transform_is_a_model_write.py`（14 例，一台无窗口宿主 + `--api-json`）：单写臂与双写臂各一段作用域，历史与撤销都在下一段脚本开头读；`tests/test_100_the_visibility_sweep_turns_sixteen_names.py` 的 visible 全集加进 `set_model_transform`（那张名单钉的就是全集，多一条可见算子必须跟着改）。
- 决定（判据这一侧）：一段作用域压了几格不按"深度加一"读——撤销之后再起的那一步会先丢掉游标之上那条尾巴，所以读的是"旧游标 + 1 = 新的深度 = 新的游标"，双写臂正落在这一条上。另一条：判据不钉 `26`，只判号是 `mmdm.api/<正整数>` 的形状，接口再换号不该让这条变红；26 这个值是下面那条读数。判据读的是 `mmdm.exe` 自己那份表（不建窗口那半），窗口程序那份表在包内文档那一步读。
- 没做的：包内那份 `docs/PYTHON-API.md` 要便携构建加打包才看得见，归收口票；全量档留给 lead。

读数：

- `mise run build` -> `[OK] build\mmdm.exe`。
- `build/mmdm.exe --api-json` -> `schema = "mmdm.api/26"`；`set_model_transform` 一条：`visible=true`、`writes=["document"]`、摘要末尾是 `set_model_transform(identity, translation, rotation)` 且中间那句是 "this call writes the document and pushes no history of its own: the scope that holds it pushes one checkpoint when it closes"；参数 `identity`（text, 必填）、`translation`（numbers, 必填）、`rotation`（numbers, 必填），声明里写着 3 与 4；`data.fields` 依次 `identity`、`translation`、`rotation`。
- 包内文档那半：拿 `build/mmdm_gui.exe --api-json`（Qt 的 bin 在 `PATH`）交给 `tools/api_doc.py` 的 `api_doc_text` / `api_doc_problems` -> `problems []`，`### set_model_transform` 一节渲染出来，带三行参数表、`writes: {document}` 与 `data: {identity:string, translation:[], rotation:[]}`。这就是打包那趟用的同一个渲染器。`mise run api-internal` 只渲染 internal 那一半，新算子是可见条目，所以不在那一份里；它报的号同样是 `mmdm.api/26`。
- `mise run test --tier fast -j 7 --pattern 'test_118_*|test_100*'` -> `passed 25, failed 0, errored 0, skipped 0, unknown 0 => green`（`test_118` 14 例 + 两条 `test_100`）。
- `mise run lint` -> 源码卫生与 QML 调用两段都过（`81 backend call(s) under src/gui/qml, all of them callable`）。
- 判据自己打出来的数：写进工程的 `translation=[1.5, -2.0, 3.25]`、`rotation=[0.5, 0.5, 0.5, 0.5]`，答案的 data 是同一份；单写臂历史 `(depth=1, cursor=1)` -> 这一段收尾 `(2, 2)` -> 撤销 `(2, 1)`，撤销退掉的那一格叫 `set_model_transform`；双写臂 `(depth=2, cursor=1)` -> 收尾 `(2, 2)`（连写两次仍只压一格，深度仍是 2）-> 撤销 `(2, 1)`，落回来的是这段作用域之前的 `translation=[0,0,0]`、`rotation=[0,0,0,1]`，不是第一次写的 `[1.5,-2.0,3.25]`；收尾那一格存的是两次里的第二次（`[-0.25, 4.0, 0.0]/[0.0,0.0,0.0,1.0]`）。四次拒绝（NaN、Inf、`#999`、位置 `"0"`）之后 document 身份一个字节没动、历史一格没多，存下来的变换还是 `[0,0,0]/[0,0,0,1]`；读回来再存回去是同一份七个数；带着 `note` 的模型与 `transform.note` 的工程写完变换后两个成员都在。
- 反证（都红）：存下来的变换没落地、拒绝却改了值、撤销后变换还在、一段作用域压了两格、撤销落在这段作用域第一次写上、写变换丢掉别的成员、算子表少一个参数。
