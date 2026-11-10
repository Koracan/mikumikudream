# 02: 求值的算子实现搬到算子层

**What to build:** 求值层今天自带四个算子实现（镜头编辑、镜头打键、IK 接管、动作编辑）。把它们搬进算子层，让求值层只剩纯求值。搬完求值层不再依赖算子层。

**Blocked by:** None (can start immediately)

**Status:** done

- [ ] 构建通过；注册表里这些名字仍在，`--api-json` 两跑的算子数与写面分布不变
- [ ] 读数：求值层对算子层的依赖消失，且求值层的文件里不再出现注册实现的那几个调用
- [ ] 相关判据（镜头、IK、动作编辑各一条）原样绿

- [x] 构建通过；两张 `--api-json` 与搬之前逐字节相同：mmdm.exe 67763 B / 71 条 / 写面 document 26、view 12、两者 5、空集 28；mmdm_gui.exe 92021 B / 111 条 / document 26、view 19、两者 8、空集 58
- [x] 求值层的链接行不再有 mmdm_operators（core、io、physics、cpu_render）；`grep -rn 'operators/' src/eval` 只剩 motion_edit.h 那一行 interaction_context.h（借条类型，票 07 删它）；`grep -rn 'log_line|param_|make_.*operator|add_operator|Registry' src/eval` 零命中。搬走 8 个文件共 1253 行（camera_edit.h/.cpp、camera_key_edit.h/.cpp、ik_takeover_operator.cpp、motion_edit_operator.cpp、operator_list.h/.cpp）
- [x] 镜头 test_391 25 例、IK 那条抓取路 test_203 9 例、动作编辑 test_269 8 例全绿
- [x] 实现落在算子层的一个目标 mmdm_operator_implementations（与票 03 搬上来的会话那十份同住一处）；声明那一摊 mmdm_operators 仍只装 registry.cpp、只链 core
- [x] 注册只有一处：operator_modules() 一行 `{"operators", operator_implementations}`，它把两个清单工厂各调一次（求值那八条构造 + session::session_operators()）；实现目标不进 MMDM_MODULE_LIBS，由 mmdm_registration 显式链一次
- [x] tests/ 一行未改：test_143 的表里还写着 mmdm_edit_operators 与 mmdm_session_operators，于是它红（只它一条），由票 03 那位整条删

算子层是一层，两个目标：声明那一摊（只链内核，按名字调用的人不被拖进引擎）与实现那一摊（读内核、求值、会话、io）。
