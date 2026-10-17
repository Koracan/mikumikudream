# H3 抽查的落点与可复跑配方（miku + lamb，0..3000）

**这一条记什么**：ADR-0001 把 H3 定义为「主观不劣（发布前抽查）」，那次抽查此前没有落点。本文件把**上个会话里项目 owner 的那次主观抽查**的范围写成可复跑的配方，并登记进 `docs/adr/0021-physics-purpose-and-criteria.md` 的 2026-10-03 修订段。

**那次抽查本身的档位：主观，没有仪器读数。** 观察 = miku + lamp、可见帧 0..3000、观察者 = 项目 owner、判据 = 整体运动符合物理直觉且无崩坏。下面带数字的读数都是**为了这份配方复跑出来的**（本文件的作者跑的），每一条都附命令；它们只证明配方可跑，**不判崩坏**。

## 资产（都在盘上）

- 模型 `.dsh/tda/miku.pmx`：Tda式ミク・アペンド，206 根骨、25164 顶点、90 刚体、69 关节。
- 动作 `.dsh/lamb/lamb-long.vmd`：第 0..7191 帧（7192 帧）。

这两份**不是一对**：动作录给的是 '真田幸村没第二ver.1.'，装载时按骨名/形态名匹配（复跑日志里逐条点名：219 条骨轨里 136 条在这台模型上不存在、76 条形态轨不存在）。**这是已知条件，不是缺陷** —— 抽查看的就是这台模型按能匹配上的那些轨跑起来的样子。

## profile 与子步

- profile = `stable`（仓库那份 `profiles/stable.json`，v2.0.0）。
- 子步 = **2**（`stable` 的 `substeps.default`；它的 `allowed` 是 1/2/4）。
- 预滚 = 混合 20 + 保持 200 **物理步**（profile 自带，不给 `--preroll` 覆写）。

## 配方（构建）

```
mise run build          # 产物：build/mmdm.exe、build/mmdm_gui.exe
```

## 配方（人看：真窗口，拖滑块 + 点播放）

```
export PATH="$PWD/.dsh/qt/6.11.2/msvc2022_64/bin:$PATH"
QT_QPA_PLATFORM=windows build/mmdm_gui.exe --timeline-window \
  --model .dsh/tda/miku.pmx \
  --motion .dsh/lamb/lamb-long.vmd \
  --start 0 --end 3000 \
  --profile stable --substeps 2
```

`--timeline-window` 不给 `--timeline-shot` 时进 `app.exec()`（`src/gui/timeline_cli.cpp:707`），窗口留给人：拖滑块、点播放。**可见范围 0..3000**（动作本身到 7191，这次只看前 3001 帧）。

## 配方（无头：窗口探针，落到第 3000 帧）

窗口探针要 Qt 在 PATH 上、平台是 `offscreen`：

```
export PATH="$PWD/.dsh/qt/6.11.2/msvc2022_64/bin:$PATH"
export QT_QPA_PLATFORM=offscreen
build/mmdm_gui.exe --window-probe --profile stable \
  --window-op open-model:.dsh/tda/miku.pmx \
  --window-op open-motion:.dsh/lamb/lamb-long.vmd \
  --window-op frame:3000
```

**注意**：`--window-shot` 在 `offscreen` 下点名失败（offscreen 平台插件没有 `RhiBasedRendering` 能力 ⇒ 视口一个像素都没画，截出来是空壳）。要图就换 `QT_QPA_PLATFORM=windows` 跑同一条 `--window-probe`，或给上面那条人看的路加 `--timeline-shot <png>`。

## 配方（CLI 臂：同一套参数复算，不是看）

```
build/mmdm.exe bake --model .dsh/tda/miku.pmx --motion .dsh/lamb/lamb-long.vmd \
  --start 0 --end 3000 --profile stable --substeps 2 --output-dir <空目录>
```

它会写出一份约 34 MB 的烘焙 VMD 与 manifest。这条臂**不是判据**：它只证明这套资产/profile/子步在 `build/mmdm.exe` 上也能跑，并把物理步数报出来。

## 复跑读数（本文件的作者跑的；命令就是上面那三条）

- **窗口探针 `frame:3000`**：墙钟约 **11 秒**（含装载），落点 `frame=3000 bones=206 physics=on substeps=2`；`[STEP] window op 2 frame:3000 ok=1 status=ok action=set_frame ... upload_frame=3000`、`[PHYSICS] window op 2 ... world_sha256=af9fc84a1668624ae456182d539769957d9516e5feed1639af7fa17542db4d93`。
- **人看那条（加 `--timeline-shot`，offscreen）**：rc=0、墙钟约 **1.2 秒**；会话报 `model 'Tda式ミク・アペンド' (206 bones, 25164 vertices) x 1 instance, frames 0..3000 (3001 frames)`、`physics profile: .../profiles/stable.json (name 'stable', schema mmdm.physics.profile/2, substeps default 2 allowed [1, 2, 4])`、`physics: profile 'stable' (exe-relative-profiles), 2 substep(s)`。
- **CLI bake 0..3000**：墙钟约 **35 秒**；`evaluated frames 0..3000 (3001 frames) x 206 bones | physics on (profile 'stable', 2 substep(s), 6222 step(s), gravity 0/-98/0)`；产物 `miku_baked.vmd` 35647959 字节、sha256 `2febb421be087254f68f2fc7e020cd0b1a855057ccb686f0fe11b4b5b852d0bd`。6222 = 预滚 220 步 + 3001 帧 × 2 子步。

## 看什么

- **崩坏**（定义见 `CONTEXT.md`）：物理驱动的骨**离开作者约束射程之后的可见解体**，判据形状 = **关节角余量与位置尺度越界**。那次抽查的结论是**没有看到**（**主观**，观察者 = 项目 owner，上个会话；没有仪器读数）。
- **别把收敛暂态读成崩坏**：起始之后动态侧被关节约束从**不可行**初态拉回可行域的那一小段是**预滚**的一部分（ADR-0022），不是可见帧里的解体。这台资产 + 这条动作的起始姿态**确实不可行**（bake 报：可见起始帧 34/34 个平移关节越界，最坏 'しっぽ２' 轴 z 0.240690 单位；9/35 个角关节越界，最坏 'アホ毛２' 轴 x 6.140 度）—— 那是动作与模型的事（**起始姿态可行性**），默认预滚把它先沉下来，所以可见帧从已经沉下来的世界开始。
- **别把穿透读成崩坏**：穿透是骨与别的碰撞体相交，可以发生在完全没崩坏的姿态里；这次抽查没有量穿透。
- 这次抽查**没有**产生任何数值阈值，也**没有**覆盖 mode-2 刚体侧、标记骨跨帧偏离、120 帧之后的自动化。范围声明见 ADR-0021 的 2026-10-03 修订段。
