# 进度：73 条算子搬了多少

测量方式（可复算）：对产品侧 `mmdm.exe --api-json` 的每个名字，看它在 `src/operators_next` 里是否有同名串。

| | 数 |
| --- | --- |
| 产品侧（今天） | 73 |
| 已在新层注册 | **67** |
| 还剩 | **6** |

## 还剩的 6
| 已在新层注册 | **64** |
| 还剩 | **9** |

## 还剩的 9，按什么挡着它们

| 算子 | 挡着什么 | 票 |
| --- | --- | --- |
| build_controllers build_ik_graph camera_set_key | 无 | 07c1（已并，见下） |
| collapse_controllers edit_camera edit_morph edit_pose ik_takeover | 手势 | 07c2（在飞） |
| status | 搬家时删 | 10b |
| render_frame | 无（无窗口那一路的画布归 10c） | 06b（已并） |

> 上表的“挡着什么”一栏保留历史，实际的 6 条是：07c2 的五条手势写 + `status`（10b 删掉 → 产品 72 条）。`render_frame` 与 `pick` 已在 06b 落地，`camera_set_key`/`build_*` 已在 07c1 落地，`open_motion`/`open_camera` 已在 07a2 落地。

## 器械

十六台探针，`instrument done steps=345 failures=0`。主文件 2063 行，超 1500 上限——票 17 在拆（每族一份文件，主文件只剩注册与总账）。
| 无（在飞） | build_controllers build_ik_graph camera_set_key | 07c1 |
| 画面与拾取 | pick render_display | 06b |
| 渲染设备（前端） | render_frame | 10 |
| 装载器的另一半 | open_motion open_camera | 07a 后半 |
| 搬家时删 | status | 10 |
