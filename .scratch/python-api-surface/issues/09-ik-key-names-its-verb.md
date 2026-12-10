# 09: ik_key 改成 ik_set_key

Parent: ../spec.md

**What to build:** ik_key 改名成与 motion_set_key、camera_set_key 同语法的名字（写这一帧某条链的开关），参数与行为逐条不变；调用点跟改，含用例、探针、夹具与它们声明的 spec 表。

**Blocked by:** 04, 05

**Status:** ready-for-agent

- [ ] 表里不再有 ik_key，新名字的参数与行为与原来逐条相同
- [ ] 读 <名词>_key / 写 <名词>_set_key / 删 <名词>_delete_key 在 motion、morph、camera、ik 四条家族里不再有例外（命令类不算）
- [ ] 涉及 IK 开关的用例与夹具全绿

