# 实测：profile 身份会漂（T17 的证据，已端到端复现）

**构造**：把仓库那份 profile 复制成一份"名字相同、值不同"的副本。

```
python - <<'PY'
import json
p = json.load(open('profiles/stable.json', encoding='utf-8'))
p['gravity'] = [0, -50.0, 0]
json.dump(p, open('.dsh/tmp/audit/namehole/stable.json', 'w', encoding='utf-8'), ensure_ascii=False)
PY
```

**跑法**（GUI 无头，路径形态的 profile，然后走菜单导出）

```
export PATH=".dsh/qt/6.11.2/msvc2022_64/bin:$PATH"; export QT_QPA_PLATFORM=offscreen
build/mmdm_gui.exe --window-probe \
  --profile .dsh/tmp/audit/namehole/stable.json \
  --window-op open-model:assets/fixtures/single-joint-pendulum.pmx \
  --window-op open-motion:assets/fixtures/single-joint-pendulum.vmd \
  --window-op export-baked-vmd:.dsh/tmp/audit/namehole/product.vmd
```

**日志里的两条（同一次运行）**

```
[INFO] physics profile: .dsh/tmp/audit/namehole/stable.json (name 'stable', schema mmdm.physics.profile/2, ...)
[PHYSICS] window op 0 has_session=1 profile=stable origin=file-path substeps=2 ...      <- 会话
...
[INFO] physics profile: D:\Koracan\source\cpp\mikumikudream\profiles\stable.json (name 'stable', ...)
[INFO] bake: evaluated frames 0..40 (41 frames) x 4 bones | physics on (profile 'stable', 2 substep(s), 302 step(s), gravity 0/-98/0)   <- 导出
```

- 会话用的是我给的那份（**重力 −50**，`origin=file-path`）。
- 导出的 bake 用的是**仓库那份**（**重力 −98**）。
- 两条路都自称 `profile=stable`，没有一步报错、没有任何断言会红。

**代码路径**：`src/gui/timeline.cpp:953`（`meta_.profile = loaded.profile.name`，只留名字，丢掉来源与字节）→ `src/gui/app_session.cpp:1418`（`params["profile"] = meta.profile`）→ `src/physics/physics_profile.cpp:412-451`（按名字重新解析；查不到就**静默回退内置默认**，只有一条 warn）。工程文件同样只存名字（`src/gui/project_file.cpp:1264-1269`）。

**射程**：只在"用路径给 profile"或"工程文件只存名字"时可达；仓库自带那份（名字即路径）不受影响。但它正是 ADR-0021 通道登记第 4 条与 ADR-0017 承诺过"不可能漂"的那一条。
