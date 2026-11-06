# 07: 点别人就是站到别人身上

**What to build:** 结构视图里点另一个模型的任何非组行（骨、IK、形态、控制器）先把当前模型换成它再选中那一行；模型行按身份切换，而不是清空选择；清空选择不再把当前模型归零；Ctrl 与 Shift 的加选、连选跨模型一律拒绝并说出理由。切换不算编辑：不进撤销栈、不亮未存盘。

**Blocked by:** 01

**Status:** resolved

- [x] 点另一个模型的骨：当前模型换了、那一根成为唯一的选中、两处读数一致
- [x] 点后面那一份的模型行就站到那一份上，选择按点击替换；取消选中之后当前模型还在原来那一份
- [x] Ctrl 与 Shift 跨模型加选被拒绝并点名理由，选择与当前模型都不动
- [x] 这一串操作不进撤销栈，也不让未存盘亮起

## Comments

Implemented and merged: commit adc5f105 (merge a041b418). a plain click on another model's row stands on that model first; clear_selection keeps the current model; cross-model add/extend/remove refused by name; criterion test_387_the_outline_switches_the_model.
