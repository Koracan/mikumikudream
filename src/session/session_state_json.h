#pragma once

//   会话状态那一份（端口与探针答案里 state 那一块）的**渲染**：把会话现读出来的那些格子填进那个
//   有类型的来源（operators/session_state.h），再由它**唯一**那个序列化点交出文本。
//
//   为什么住**这一侧**（会话库；它不链 Qt）：读它的一边是窗口那一跑、另一边是没有界面层的宿主，而
//   "这一份长什么样"与"谁在问"无关 —— 渲染只有这一处实现，谁都不许再拼第二遍（格子数、键序与
//   "哪几格什么时候缺席"住在 operators/session_state.h 那张表里）。给定那几个 flags 就能直接调用，
//   **不需要任何视图**。
//
//   它落在会话库这一侧的名字空间里（AppSession 也住在它里面）：调用点因此不必逐个限定。
//   自带界面层的那台宿主只是把**它自己那两格**（有没有真窗口 / 它自称的 surface）交进来，
//   渲染这件事不在界面层。

#include "session/app_session.h"   // AppSession / AppEvidence / AppAppearance / AppDigest

#include <string>

namespace mmdm {
namespace gui {

// 会话状态的机器可读形态（**现读**，不是缓存的一份）。脚本、探针、窗口那一跑与没有界面层的宿主
// 读的都是这一个函数。
//
// evidence 非空 ⇒ 这是**点名要证据**的那条动作的答案：多出来的是产物那两格。别的答案里一格都不带，
// 所以"常规答案里有没有它"这件事只有一个答案（就是这一格传没传）。
//
// appearance 非空 ⇒ 这是**点名要外观**的那条动作的答案：多出来的是装配那几格（身份 / 帧号 /
// 顶点 / 索引）。digest 非空 ⇒ 这是**点名要摘要**的那条动作的答案：多出来的是作用域与那 64 位
// （与帧有关的两个作用域再带上它是哪一帧的）。三次点名各管各的：点名了一条不会顺手带上另一条。
//   这里**没有**"有没有真窗口"那一格（哪一个宿主在问都一样）：会话里没有"窗口"这个概念 —— 它是
//   宿主的事实（谁在问、谁答得出），所以这一份渲染的入参只有"谁在问"（surface）与会话自己。
std::string session_state_json(const AppSession& session, const std::string& surface,
                               const AppEvidence* evidence = nullptr,
                               const AppAppearance* appearance = nullptr,
                               const AppDigest* digest = nullptr);

}  // namespace gui
}  // namespace mmdm
