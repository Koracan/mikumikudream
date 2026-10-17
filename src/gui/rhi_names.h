#pragma once

//   后端名的**接受集合**只有这一份：它现在住在会话库（session/viewport_backends.h，一份 Qt 无关的
//   声明 + 一个字符字面量）。这里只是界面层那一侧的薄壳 —— 界面层那几处（入口声明表的 --backend 那句
//   帮助、gui/viewport_cli.cpp 的具名拒绝、gui/viewport_rhi.cpp 的名字 -> QRhiWidget::Api 映射）
//   继续 include 自己这一层的那份头，读到的是**同一个符号**，没有第二份取值。
//
//   为什么搬下去：读这份名单的还有算子层（session/viewport_dump_operator.cpp 的 --backend 判决），
//   而命令行那个程序不链界面层 —— 一份名单若能有两个住处，它就会漂成两份。
#include "session/viewport_backends.h"
