# 03: 删掉两条"恢复历史记录"的算子

**What to build:** `motion_restore_record` 与 `motion_restore_morph_record` 消失。"把一个键退回上一次的样子"由 `undo` 负责，"删掉一个键"由骨头、morph、镜头三道对称的删除门负责。删完顺带把只服务于它们的历史取值与文案收干净。

**Blocked by:** 02（morph 的删除门要先在，否则 `delete_key` 的 morph 行无处可去）

**Status:** ready-for-agent

- [ ] `--api-json` 里不再有这两个名字；调它们得到"没有这个名字"
- [ ] `delete_key` 删一个 morph 键成功，走的不是"恢复历史"那条路
- [ ] `undo` / `redo` 的答复与今天一致；历史里不存在这两条算子留下的痕迹
- [ ] 只剩一个写镜头键的实现还在用镜头键写入那段代码时，它被保留；没有调用者的部分一并删掉
- [ ] 算子表版本号已加一；包内 PYTHON-API 重新渲染
