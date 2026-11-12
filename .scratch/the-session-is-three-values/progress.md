# 进度：73 条算子搬了多少

测量方式（可复算）：对产品侧 `mmdm.exe --api-json` 的每个名字，看它在 `src/operators_next` 里是否有同名串：

```bash
./build/mmdm.exe --api-json | python -c "import json,sys;print('\n'.join(o['name'] for o in json.load(sys.stdin)['operators']))" | tr -d '\r' | while read -r n; do git grep -q "\"$n\"" -- src/operators_next && echo "yes $n" || echo "no  $n"; done | sort | uniq -c -w3
```

| | 数 |
| --- | --- |
| 产品侧（今天） | 73 |
| 已在新层注册 | **59** |
| 还剩 | **14** |

## 还剩的 14，按什么挡着它们

| 挡着什么 | 算子 | 票 |
| --- | --- | --- |
| 无（在飞） | build_controllers build_ik_graph camera_set_key | 07c1 |
| 手势（在飞） | collapse_controllers edit_camera edit_morph edit_pose ik_takeover | 09b → 07c2 |
| 画面与拾取 | pick render_display | 06b |
| 渲染设备（前端） | render_frame | 10 |
| 装载器的另一半 | open_motion open_camera | 07a 后半 |
| 搬家时删 | status | 10 |
