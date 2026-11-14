# 10g: 影子树回正名（删 `_next`）

**What to build:** 三个影子树接过产品的名字：`src/session_next`→`src/session`、`src/operators_next`→`src/operators`、`src/host_next`→`src/host`；CMake 目标 `mmdm_session_next`→`mmdm_session`、`mmdm_operators_next`→`mmdm_operators`、`mmdm_host_next`→`mmdm_host`、`mmdm_python_host` 照旧；include 前缀同上。schema 也去掉那个词：`mmdm.api.next/2` → `mmdm.api/2`。

命名空间不用改（早就是 `mmdm::session` / `mmdm::operators` / `mmdm::host`）。

**Blocked by:** 无（旧目录已删）

**Status:** ready-for-agent

- [ ] 三个目录改名；`git grep -n '_next' -- src CMakeLists.txt cmake` **为空**（历史报告与 `.scratch` 不算）
- [ ] `git grep -n 'mmdm.api.next' -- src docs` **为空**
- [ ] `--api-json`：72 / 111 条名字不变；**唯一的差异是 `schema` 那一格**（贴出来，其余逐字节相同）
- [ ] 器械 `steps=483 failures=0`；fast 134；**self-test 383**；full 196；pack 绿
- [ ] 同一枚 exe 同输入两次输出逐字节相同
- [ ] 纯改名：`git diff` 里除了重命名、include 行、CMake 行与 schema 那一串，没有第三样东西

## Comments

为什么要紧：`_next` 是迁移期的方向标，产品早就不在那条路上了。留着它等于在仓库里留一句“这是新东西，旧的还在”——旧的已经不在了。

schema 从 `mmdm.api.next/2` 变成 `mmdm.api/2`：**`/2` 是这一份表的版本**，前面那个词是临时标记。旧产品的 `/26` 已经随旧层消失，所以 `/2` 不会与任何东西撞名。
