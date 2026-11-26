# 03: 界面侧持结构，QML 仍拿文本

**What to build:** 结构视图与它的树模型在 C++ 侧持结构；QML 侧仍以身份文本作为这一行的名字，点击交回来时在界面层入口解析一次。底色、主选中与祖先展开的规则不变。

**Blocked by:** 02

**Status:** resolved

- [x] 界面侧的 C++ 不再按身份文本比较或建立行表
- [x] QML 的输入输出仍是身份文本；进来时解析一次
- [x] 同一批点击与选择驱动的读数与改前一致（底色、主选中、成员集合）
- [x] 改名显示枠或骨之后选择不跳到别的行

## Comments

- e0b5a4ad the structure view and its row model hold identities while QML still names a row by its text; 297 rows, 15 folded, the current row, the marked rows and both indicator rects read identical to the pre-change binary.
