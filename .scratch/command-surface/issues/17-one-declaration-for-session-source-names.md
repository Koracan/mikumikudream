# 票 17：会话来源的名字在三族里是同一份声明（实测：`--model` 现在有三个意思）

## 背景（实测读数，不是推测）

票 06 建了 `src/gui/param_groups.{h,cpp}` 的会话来源参数组，票 07 把视口那一组也搬了进来，
但**只有时间轴一族真的拼了会话来源组**。我在合并后的 master 上逐入口渲染帮助、抽出 `--model` 那一行：

```
distinct --model help lines: 3
  [optional] the model (.pmx) to load; bone, vertex and normal fingerprints come from the evaluator's own skinning…
      timeline_dump, timeline_window, timeline_probe
  [required] the PMX the geometry comes from: the evaluator's own skinning result, read once and placed as two instances
      viewport_dump, viewport_render
  [optional] the PMX model whose handles this session poses; bone, vertex and normal fingerprints come from the…
      gizmo_dump, gizmo_probe, gizmo_window
```

**同一个名字，三句话，连"必填/可选"都不一样。** 这正是 spec 说这个 epic 要拆掉的那件事
（"今天 --model 在三族里有三个意思"）。参数组的机制建起来了，可它没有兑现承诺。

## 要的结果

* **三族的会话来源名字读的是同一份声明**（名字 + 那句话的含义），逐字相同，判据双向钉住；
* **"必填"是每个入口自己的事实**，允许不同，但每个不同的地方要写清理由 —— 组声明的是"名字与含义"，
  不是"这个入口能不能没有它"。所以形状上：`entry_params({...}, session_source_params())`，
  需要收紧的入口在**取值期**点名拒绝（`entry 'viewport_dump' requires --model …`），而不是靠声明里那个 bool；
* 票 07 报的两个阻塞项要有结论，二选一都行，但必须落到代码与判据上：
  1. `camera-aspect` 与手柄一族冲突（那一族的宽高比**就是**视口那一对像素）；
  2. `project-load` / `no-frame-cache` 手柄一族**没有实现**。
  如果结论是"组要拆开"，那就拆成"三族都实现的那些"与"只有某些族实现的那些"两组，
  并且判据要跟着说清：**拼了组的入口之间逐字相同，没拼的要在这张表里点名并写理由**
  （票 06/07 已经建了 `NOT_JOINED_YET` 这张表，扩展它）。

## 不许做的事

* 不许为了让判据绿而把 `--model` 的必填性"统一"成声明里的一个 bool —— 那会把"这个入口没有模型就跑不了"
  这条真实事实藏进一句共同的措辞里。
* 不许声明一个入口不接受的参数（那正是本 epic 要拆的病）。
* 不许改相机矩阵/指纹的数值（`camera-aspect` 若要接线，先证明产物字节不变）。

## 判据（正控 + 反证）

* 正控：三族的会话来源名字集合与那句话**逐字相同**（从二进制渲染的帮助里读，不读源码字面量）；
* 反证：给其中一族的那句话改一个字 ⇒ 红并点名是哪一族、哪个名字、漂在第几个字符；
* 反证：从某一族抽掉一个组成员 ⇒ 红（"声明了组里任何一项的入口必须在表里"）；
* 反证：给某一族多声明一个它不接受的参数 ⇒ 产品必须在取值期点名拒绝（不是静默收下）。

