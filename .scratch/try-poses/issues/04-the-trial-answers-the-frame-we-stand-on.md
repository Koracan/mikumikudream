# 04: 试算：当前帧的真实报告

**What to build:** 一条新算子 `try_poses(frame, candidates)`，Visible 注册，参数类型的闭集加一格结构化的候选组。这一票只做 `candidates` 为空的那一半：答案报会话当前站着那一帧的真实报告——部位对自动成对、按顶点档位分三档、扣掉静置基线、每次穿透带归属。骨侧部位取表示枠，顶点侧取材质，档位由主导权重那根骨是不是物理骨骼决定；顶点到骨的反向索引、顶点侧部位、档位与静置基线都按资产版本算一次、住派生存储。帧不是当前帧、或会话不在导出预览时具名拒绝。

**为什么它是真事：** 这是整条判定的竖切。它一旦在，写脚本的人手上一把尺子就有了，而"降了多少"从此有一个能当分母的零点。

**Blocked by:** 02

**Status:** ready-for-agent

- [ ] 空候选答出三档各三个数与归属，归属指向那一对部位、那个顶点与深度；数字与样机说明里手算的深度一致到小数点后两位。
- [ ] 同部位内部的穿插不计、与被测顶点共用顶点的三角形不计——各有一样机场景判得出来。
- [ ] 扣基线：静置那一帧的答案里，天生交叠的那一对超阈顶点数为零。
- [ ] 帧不是当前帧、会话不在导出预览，各是一次具名拒绝，名字说得出是哪一条。
- [ ] 反证：把基线那一格换成零，判据必须红并点名是哪个数变了。

## Pinned by the tech lead（实现前已定，不要重新讨论）

同一条决定里没写到的三处空档，由我按 ADR 0061/0062/0063 的口径补齐；补的两条已写进 ADR 0062 的正文。

### 参数类型那一格：`TurnGroups`

- `ParamType` 闭集加一格 `TurnGroups`；`param_type_name` 答 `"turn groups"`；`type_expectation` 答英文一句（一条 turn 是五项：骨名、轴向三个数、角度）。
- 值是一个 trivially copyable 的定长结构：`kTurnGroupsAtMost = 32` 组、`kTurnsAtMost = 96` 条 turn（全场合计，组与组之间按边界切分）、一条 turn 固定五项 `bone, ax, ay, az, angle`。超出上限是**具名拒绝**，不是截断。
- **位置式，不是字典式**：一条 turn 在 Python 侧是一个五元列表 `["bone.leg", 0.0, 1.0, 0.0, 12.0]`，一个候选是若干条 turn 的列表，`candidates` 是这些列表的列表。理由：通道曲线的先例就是"四个数打包成一组"的位置式打包；而"骨名 + 轴向三个数 + 角度"这句话本身也是位置式的。不要给三项起名字（不起名字就没有第二份闭集要同步）。
- 取值格 `values` 留空（自由取值），一条 turn 的写进参数说明（`help`）里。
- 新增一个 `NativeValueKind`；`kind_of` 认得"列表的列表，每条是五项、首项 str、中间三项数、末项数"；`native_kind_problem` 为它加一格；`a_parameter_of_call` 加一个 case，逐项校验类别、按组切边界、最后一次 `put_param`。
- 既有那条 `ChannelCurves` 走过的坑要一起走：`put_param` 重载、`param_turn_groups` 读取器、`Registry::add` 的上限守卫、`ParamValue` 变体加一格、以及 `static_assert(std::is_trivially_copyable_v<ParamValue>)` 必须仍然成立。
- 包内散文 `tools/package_docs/api_doc_prose.md` 里那句"文本是 str、整数是 int……曲线是声明的通道名到四个数的字典"要就地改成也说到这一格。**不要**新增行：那份散文有 120 行的上限，现在用了 117 行。散文里不许点名任何东西（名字只能走 `{{parameter:x}}` 一类标记），也不许出现表格与裸数字。

### 答案的键名

照 spec 的接口契约，注册时照抄：

    frame: int
    model: string
    preview: string
    parts: { bone_groups: int, vertex_groups: int }
    approximation: {
      rigidly_followed_bones: int,
      bones_kept_at_truth: int,
      physics_stepped: bool,
      skipped_part_pairs: [ { a: string, b: string } ]
    }
    candidates: [
      {
        index: int,
        tiers: {
          hard_to_hard: { vertices: int, deepest: number, depth_squared_sum: number },
          hard_to_soft: { ... 同上三者 ... },
          soft_to_soft: { ... 同上三者 ... }
        },
        worst: { a: string, b: string, vertex: int, depth: number }   // 这个候选最深的那一次；一次都没有时是 null
      }
    ]

`skipped_part_pairs` 在这一票里是空表（这一票没有退路可走，全部部位对都要测）；它在票 06/08 才有内容。

### 部位与档位的两处空档（已写进 ADR 0062）

1. **三角形那一端的档位**：三个顶点里有一个是软的，这个面就是软的；三个都硬才是硬面。
2. **静置基线怎么扣**：按（顶点，部位对）逐条记静置姿态下的深度，判定时相减并在零处截断；截断之后**严格大于零**才算穿进去了。所以没有"阈值"这个参数，也没有一个魔法常数——静置那一帧的穿透数恒为零是靠这条代数关系，不是靠调参。三档里的三个数都只统计"算穿过"的那些顶点。

### 判定的两端都是顶点侧部位

穿透是"顶点 V 落进三角形 T 的内侧"，部位对是（V 的顶点侧部位，T 的顶点侧部位），两边都取材质。骨侧部位（表示枠）是另一个派生量，它的可观察面是 `parts.bone_groups` 与将来的"被跳过的部位对"；它**不参与**判定几何。这符合 ADR 0063 里"裙子的顶点当然挂腿骨上，只按骨分裙子就成了腿"那一段。

