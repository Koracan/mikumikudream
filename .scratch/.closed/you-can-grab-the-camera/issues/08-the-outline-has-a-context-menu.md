# 08: 大纲有右键菜单，模型删得掉

**What to build:** 结构视图的右键张开一张菜单：右键先落定那一行（沿用控件的默认），菜单项只作用于鼠标下那一行，那一行没有可用项就不开菜单。第一批两个客户：模型行的"删除模型"（一条算子、一条撤销、不弹确认框；删掉当前模型时选择清空，删别的模型时选择不动），相机行的"视角附着到相机"（与 View 菜单那一行是同一个动作、同一格勾选态）。探针能读出菜单项的名字与启用、勾选态。

**Blocked by:** 06、07

**Status:** resolved

- [x] 右键模型行出现"删除模型"；选它之后那一份被删、后面的模型上移一位、身份退休
- [x] 删掉当前模型时选择清空、高亮不落到别人身上同号的骨；一条撤销能整份拿回来
- [x] 右键相机行出现"视角附着到相机"，勾选态与 View 菜单那一行一致
- [x] 右键一个没有可用项的行不开菜单，选中也不被它弄乱
- [x] 探针那一步印出菜单项的名字与状态，判据读的就是它印的那两行

## Comments

Implemented and merged: commit 64c2cdc5 (merge 08b8f7c4). the structure view's right button is a menu (delete model, attach view), delete_model clears the selection when it takes the standing model, and one probe seam structure_menu prints the items; criterion test_396.
