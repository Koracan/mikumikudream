# 04: ADR 里的「材料」指向一次性路径，其中四条已经指空了

**What to build:** 让 ADR 里的证据指针要么指得到、要么写明「这份材料是一次性的、已不在」。

**Status:** ready-for-agent

## 事实（2026-10-02 集成 physics-preroll 时 grep 出来的）

`docs/agents/dsh-layout.md` 把 `.dsh/wt/**` 定为 **(a) 一次性、库永不可依赖**。但 ADR 里有一批「材料」指针指的正是这一类路径，其中这几条**已经指空**：

- `docs/adr/0011-fk-ik-round-trip-is-bit-exact.md:42` → `.dsh/wt/t42/build/t42/REPORT.md`
- 同文件 `:61` → `.dsh/wt/t43b/build/t43v/REPORT.md`
- 同文件 `:132` → `.dsh/wt/t44/build/REPORT.md` 与 `build/t44v/`
- 同文件 `:222` → `.dsh/wt/t45/build/t45v/REPORT.md`

（`assets/oracle/*/provenance.json` 里的 `.dsh/wt/t28ik/...` **不算**这一类：那是采集时**当时**的路径记录，是历史事实，不是「去找材料」的指针。）

## 为什么值得修

ADR 是长期文档，读者会按「材料」去核对结论；指空之后读者只有两个选择：信，或者怀疑。本仓已经有一处做对了的先例可以照抄 —— `physics-preroll` 那两张票把观测的**原始数据与复跑脚本**都并进了库（`.scratch/physics-preroll/evidence/` 与 `evidence-09/`），ADR 因此指得到东西。

## 要做

对每一条指针选一条并在 ADR 里写明：

1. **并进库**（若材料还在、且是结论的依据）：把最小可复核的那一面入库（原始数据 + 复跑脚本 + 哈希），指针改成入库后的路径；
2. **改写**：材料确实是一次性的（已删、或本来就是过程产物）⇒ 把指针改成「这份材料是一次性的、已不在」，并保证 ADR 自己带**足以复核结论的数字与复跑方式**；
3. 顺带把这条**做成判据**：ADR 里的 `.dsh/` 路径应当被判为「不许出现，除非同一行写了它是一次性的」—— 本 feature 的 `test_69_strings_point_at_real_things` 已经在管「文档里的路径要指得到东西」，看它能不能覆盖 ADR 这一类。

## Comments

### 2026-10-02 同一类错误在 physics-preroll 里被当场修掉的两处（先例）

- `tools/mmd_harness/README.md` 原来指 `.dsh/wt/preroll-09/.dsh/mmd-probe/**`（票 09 的一次性诊断脚本，从未入库）；集成时改成已入库的三个脚本 + `evidence-09/`，并明说那些诊断没有入库。
- 票 08 的观测证据原本只在工作树里；集成时把输入 VMD、MMD 自己的导出与逐帧平移并进了 `.scratch/physics-preroll/evidence/`（ADR-0021 指得到）。
