# 09: ik_key 改成 ik_set_key

Parent: ../spec.md

**What to build:** ik_key 改名成与 motion_set_key、camera_set_key 同语法的名字（写这一帧某条链的开关），参数与行为逐条不变；调用点跟改，含用例、探针、夹具与它们声明的 spec 表。

**Blocked by:** 04, 05

**Status:** resolved

- [x] 表里不再有 ik_key，新名字的参数与行为与原来逐条相同
- [x] 读 <名词>_key / 写 <名词>_set_key / 删 <名词>_delete_key 在 motion、morph、camera、ik 四条家族里不再有例外（命令类不算）
- [x] 涉及 IK 开关的用例与夹具全绿

## Comments

分支 `pas-08`：认领 `8cd5e65d`，改名提交 `5a1e3a4a`（17 个文件，31 增 31 删）。

读数：

- `mise run build` 过。
- `build/mmdm.exe --api-json` 95 条算子：`ik_key` 不在，`ik_set_key` 在；把名字摘掉之后整条表项逐字段相同（`chain`、`frame` 必填，`driven`、`model` 可选；summary、writes、data 一字未动）。
- 四条家族今天的长相：motion、morph、camera 各有 `*_key` / `*_set_key` / `*_delete_key`；ik 只有写的那一半 `ik_set_key`（看链是 `ik_chains`，清这一帧的记录是 `ik_set_key` 不点 driven），写算子不再有没有动词的例外。
- 用例：`test_9*.py` 46/46、`test_45` 9/9、`test_88` 7/7、`test_101` 7/7、`test_119` 6/6、`test_143` 8/8、`test_144` 11/11、`test_146_a` 5/5；整树 `--tier fast` 719/719、`--tier self-test` 392/392。

一个字没改的地方（都不是算子名）：`src/fixtures/dsl/spec_language.h` 的 `io::VmdIkKey ik_key`、`spec_tables_vmd.cpp` 的记录表项 `{"ik_key", ...}` 与它的拒绝语、`assets/specs/*.spec` 的 `ik_key frame=… visible=…`、`test_45` 的 `IK_KEY`、`test_119` 的方法名与 `no_ik_key`、`test_14` 里那个 C++ 辅助 `ik_key(...)`。

偏差：无。

