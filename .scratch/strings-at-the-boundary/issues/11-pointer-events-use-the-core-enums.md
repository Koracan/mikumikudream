# 11: 指针事件用核心的 enum

**What to build:** 界面层自己那一份指针事件把阶段与按钮存成文本，而核心层早就有这两个闭集的 enum 与名字函数。改成：事件本身带 enum，窗口那一侧在车接处解析一次，答案出口用名字函数写回；界面层里那一串按字面比的判断改成对 enum 的判断。

**Blocked by:** 01

**Status:** resolved

- [x] 指针事件的阶段与按钮在界面层内部不再以文本流动
- [x] 算子口仍然接受 press、move、release 与 left、middle、right，闭集外的值照样被拒
- [x] 同一串鼠标动作产生的手势与改前一致（同一批脚本驱动的读数相同）
- [x] 闭集加一个值时，名字表与 enum 的对账编译不过

## Comments

- 35fab3b0 the two closed sets in src/core/editor_camera.h carry kCount, a names table and a static_assert, and the name the port accepts is the name the table spells (Drag became Move, Other is gone because nothing wanted a fourth button: a button outside the three is std::nullopt). The event carries the enums, the port parses once, and the phase/button/last_phase answer cells are written through the name functions. A 513-line reading driven on the old and the new binary is identical, and --api-json is byte-identical. The timeline own gesture in interface_time.cpp stays its own closed set: same three words, different fact, and merging them would give the timeline a wheel it cannot use.

- The published port file and the [PORT] line in src/gui/window_gesture.cpp now take write_control_port_limits and write_control_port_limits_text directly instead of embedding the string forms, and the file stays byte-identical.
