# 03: 被记账的文本必须有确定行尾（机器判）

**What to build:** 一条守卫：**凡是被记账的文本对象，必须落在一条 `eol=` 或 `-text` 规则下**。判据用 `git check-attr`，红的时候点名是哪个路径没有规则。

**Blocked by:** 01

**Status:** ready-for-agent

- [ ] **被记账路径清单**写成一个可读的表（新模块或新测试里的常量），至少覆盖：
  - 测试里被钉的对象：`assets/oracle/**`（json/jsonl/provenance）、`licenses/Qt-{LGPL,GPL}-3.0.txt`、`profiles/stable.json`、`scripts/mmd_oracle_collect.py`、`tools/saba_harness/**`
  - **文档里给读者的复算配方**指向的路径（"有人会去 `sha256sum <path>`"也算被记账）——面就是 `tools/check_purged_summaries.py` 的登记面；逐条核对后再写进清单
- [ ] 判据：对清单里每一条跑 `git check-attr text eol -- <path>`，任一条 `unspecified` ⇒ 红，并点名路径 + 告诉它该加哪种规则（CRLF 事实 → `text eol=crlf`；数据 → `text eol=lf`）
- [ ] 清单**自身**被判：条目必须仍存在（陈旧判红），且清单不许为空（红路径的另一半）
- [ ] ★ docstring 里诚实标注局限 ★：新增一口 pin **不会**自动进清单，靠"改 pin 必须同时加清单条目"的文档规则 + 陈旧检查兜底；这是**手维护面**，不假装它自动
- [ ] 反证 A：删掉 `assets/oracle/.gitattributes` 里的 `*.jsonl text eol=lf` ⇒ 守卫必须红并点名受影响的具体路径
- [ ] 反证 B：往清单里加一条不存在的路径 ⇒ 陈旧检查必须红
- [ ] 三条原始输出（改前 → 改后 → 反证）进 Comments
- [ ] 不要提交

## Comments

**为什么这条守卫值得存在**：本轮的根因不是"某个人写错了"，而是"**没有规则的地方也允许被记账**"。票 01 把今天被记账的路径都补上了规则；只有这条守卫能让它**不再复发**——而它的红路径天然存在（抽掉一条规则即红）。

## 实现轮回报（2026-09-30）

**判据本体**：「tools/check_recorded_bytes_eol.py」（清单 8 条 + 逐文件强制两条；判据就是「git check-attr text eol」；
红的话点名路径并告诉它该加哪种规则）。**守卫轮**：「tests/test_61_recorded_bytes_eol.py」（7 条）。

**改前（原始输出，「git check-attr text eol -- <path>」）**

       profiles/stable.json: text: unspecified | eol: unspecified
       scripts/mmd_oracle_collect.py: text: unspecified | eol: unspecified
       tools/build.bat: text: unspecified | eol: unspecified
       tools/saba_harness/saba_dump.cpp: text: unspecified | eol: unspecified
       assets/oracle/t11-two-key-attribution/oracle.jsonl: text: unset | eol: unspecified   （当时是 *.jsonl -text）
       licenses/Qt-GPL-3.0.txt: text: unset | eol: unspecified                             （当时是 * -text）

**改后**

       [OK] 被记账的 829 个受控文件都有确定行尾（清单 8 条；git check-attr 逐条核过）

   命中：assets/oracle/** 53 / licenses/** 3 / profiles/stable.json 1 / scripts/mmd_oracle_collect.py 1 /
   tools/saba_harness/** 8 / tools/*.bat 13 / assets/fixtures/** 50 / third_party/** 701

**反证（逐条红/绿）**

       (ii)   抽掉 assets/oracle/.gitattributes 的 eol 规则 ⇒ [EOL] assets/oracle/sample/oracle.jsonl 没有确定行尾：…
              （点名具体路径，并告诉它该加 text eol=lf）
       (ii-b) 只写 text（没有 eol）⇒ [EOL] … 规则不完整 …（"blob 归一化 + 检出随 autocrlf"仍然平台相关）
       (iii)  清单里加一条匹配不到任何文件的条目 ⇒ [STALE] assets/nowhere/** …
       (iv)   把一条的期望值改掉 ⇒ [EOL] … 的规则与清单不符 …
       (v)    清单空 ⇒ [D] 清单是空的 …

**清单是手维护面（局限写清）**：新增一口 pin **不会**自动进清单；靠"改 pin 时必须同时加清单条目"这条文档规则
+ [STALE] 那条陈旧检查兜底。清单里也**跳过 .gitattributes 自己**：没有守护记它的字节，而且它是规则的载体。

**补记（退役，后一轮）**：`tools/check_purged_summaries.py` 已**退役并删除**（它是那份第三方见证的一次性清理判据）。
本票面把它当**形状先例 / 判据面**引用的地方，请看 `.scratch/verify-suite/issues/01-retire-the-purge-judge.md`
（那里有退役前的最后一次输出与名字清点）；本票自己的结论不受影响。
