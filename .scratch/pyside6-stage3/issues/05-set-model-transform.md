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

- 提交：本条提交（分支 `stage3/05-transform`，父提交 `92dc5d8e`）。
- 纯写门：`src/session/edit_data_write.h` 的 `ModelTransformWrite{model, transform}` 与 `write_a_model_transform`。它只换静态那一半，新的 `ModelValue` 由 `(model_identity, StaticValue(transform), motion, record)` 拼回，所以模型号、动作与那条记录（连它带的未知成员）原样留着；唯一能拒的是位置指向不存在的模型，那时原值原样交回并给一句理由。
- 算子：`src/operators/scene_family.cpp`，与 `move_model` 同族。身份走 `model_a_call_names` 的 `written=true` 那一支，所以裸位置被按"不是身份"拒；七个数按落进 `InstanceTransform` 的那个 `float` 逐个 `std::isfinite`（`1e300` 这类转 float 成 Inf 的也一并拒掉）。成功时只调一次 `a_model_transform_written`，自己不推历史；答案的 data 读的是落地之后那一格，不是入参。
- 答案 data 三格：`identity`、`translation`（3 个数）、`rotation`（4 个数），由 `declares_data` 声明，包内文档那一行由它渲染。
- `MMDM_API_VERSION`：25 → 26（05 与 06 合起来这一次加一，06 不再加）。
- 判据：新增 `tests/test_118_the_transform_is_a_model_write.py`（11 例，一台无窗口宿主 + `--api-json`）；`tests/test_100_the_visibility_sweep_turns_sixteen_names.py` 的 visible 全集加进 `set_model_transform`（那张名单钉的就是全集，多一条可见算子必须跟着改）。
- 决定（不改 spec）：判据不钉 `26`，只判号是 `mmdm.api/<正整数>` 的形状；接口再换号不该让这条变红。26 这个值是下面这条读数。判据读的是 `mmdm.exe` 自己那份表（不建窗口那半）；窗口程序那份表在包内文档那一步读。
- 没做的：包内那份 `docs/PYTHON-API.md` 要便携构建加打包才看得见，归收口票；全量档留给 lead。
