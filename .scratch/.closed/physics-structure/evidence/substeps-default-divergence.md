# 实测：子步默认值在入口之间不一致（T16 的证据）

**对象**：`.dsh/tda/miku.pmx` + `.dsh/tmp/bow.vmd`，帧 0..120，物理开。

**跑法**

```
build/mmdm.exe dump_bones --model .dsh/tda/miku.pmx --motion .dsh/tmp/bow.vmd \
  --start 0 --end 120 --profile stable            --output n1.jsonl   # 默认 N=1
build/mmdm.exe dump_bones --model .dsh/tda/miku.pmx --motion .dsh/tmp/bow.vmd \
  --start 0 --end 120 --profile stable --substeps 2 --output n2.jsonl  # bake/GUI 用的 N=2
```

**读数**

- 比较了 24926 条 `(帧,骨)` 矩阵。
- **8591 条至少有一个分量不同**。
- 世界位置最大差 **0.986421 单位 @ (帧 27, 骨下标 21)**。

**为什么这是不一致而不是"两个配置"**

`src/eval/dump_bones_operator.cpp:132` 把默认写成 1，加载 profile 之后只校验"1 在允许集合里"（`:211-216`）；而 `src/bake/bake_operator.cpp:537` 用的是 `profile.substeps`（stable 的默认是 2）。也就是说**同一份 profile，走 dump_bones 与走 bake/GUI 是两个不同的物理离散化**——而 `profiles/stable.json` 自己写着「换了 --substeps 就不要指望与 stable profile 的逐帧结果一致」。

**射程**：`export_abc` 同病（`src/export/export_abc_operator.cpp:292`、`:328`）。
