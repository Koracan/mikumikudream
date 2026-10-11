//   把会话借给一次算子调用：**借哪一份由算子自己的声明决定**（Operator::writes_edit_data）。
//
//   为什么要有这一处：读一条请求与"这份数据可能变"是两件事，而借哪一份决定了后者成不成立 ——
//   可变那一扇门（TimelineSession::scene_for_write_back）自己会记一笔"可能变了"，于是读的人借它
//   就会让编辑版本号涨，身份那一格（帧缓存条目、面板那一行、每条请求的读数）只因为"中途有没有
//   人读过"而不同。只借到只读视图的人结构上写不了（拿到的是 const 视图，不是那种"可以改"的
//   借用），那一笔也就不该记。
//
//   谁借哪一份不问宿主的名单、问算子自己的声明：声明了 writes_edit_data 的算子是写的人，拿可变
//   引用（两扇门各记那一笔）；其余算子是读的人，只拿只读视图。名单在宿主里再抄一份，两处迟早会漂。
#pragma once

#include "operators/interaction_context.h"

#include <string>

namespace mmdm {
namespace gui {

class TimelineSession;

//   借完由调用方接着填这个上下文剩下的格子（选择 / 游标 / 事务 / 摘要的宿主视图）。
//   还没有会话（这个前端没有时间轴）时四格都空：算子自己的 poll 照旧具名拒绝。
void borrow_session_for_operator(const std::string& operator_name, TimelineSession* session,
                                 InteractionContext* ctx);

}  // namespace gui
}  // namespace mmdm
