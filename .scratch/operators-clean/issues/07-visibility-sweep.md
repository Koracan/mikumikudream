# 07: 可见性一次性翻正

**What to build:** 可见性按"控制端口用户是否需要它"重排。九条转 visible：`beat_viewport`、`refresh_widgets`、`properties`、`playback`、`timeline`、`discard_candidate_pose`、`keymap`、`window_key`、`window_pointer`。七条转 internal：`select_bone`、`select_model`、`switch_physics`、`model_usage`、`appearance`、`dump_bones`、`pixel_of`。其余控件门与控件读数保持 internal。

**Blocked by:** 01、03（这两个票会删掉一批名字，可见性清单要在名字定下来之后一次翻完）

**Status:** ready-for-agent

- [ ] `--api-json` 的 visible 集合与这张清单逐条相符，没有多也没有少
- [ ] 转 internal 的那七条仍可调用、答复不变，只是不再出现在包内 PYTHON-API
- [ ] 转 visible 的九条在包内 PYTHON-API 里各有自己的一节，参数与数据格由表渲染
- [ ] 包内文档里不再有"脚本收尾时那两个算子"这种只在 internal 里成立的句子
- [ ] 算子表版本号已加一
