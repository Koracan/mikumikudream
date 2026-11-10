#pragma once

namespace mmdm {

//  一次 kill 请宿主那条线程上正在跑的那一段停下来：提的人是端口那一条线程（只有它知道 kill 来了），读的人是正在跑
//  那一段自己（一条循环、一次等待）—— 解释器那条中断是同一件事的另一半，它由 CPython 自己读。这一格只说"有人请它停"，
//  不说它停了没有；下一个请求开跑之前把它清掉，于是没人按过的那一次请求不会捡到上一次的旗子。

void ask_the_running_call_to_stop();
bool the_running_call_was_asked_to_stop();
void forget_the_stop_request();

}
