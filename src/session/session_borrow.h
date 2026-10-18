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
//
//   上面那条规矩住在这个文件里（只有这一份）。而"一次调用借的上下文里带哪几格、这个前端的会话与
//   宿主怎么被拿到"也住在它旁边：SessionBorrow 是**前端**那条路唯一的一手 —— 有会话的四条路
//   （窗口控制台 / 脚本入口那条 Python 出口 / 控制端口上脚本那条与 invoke 那条，后两条借的是宿主
//   给出的那一份会话访问）都拿它借，于是"一个算子在这个前端看到什么"不可能一处说一套。没有会话的
//   那一侧（命令行那个程序）根本没有借条，算子自己的上下文规则照旧具名拒绝。
#pragma once

#include "session/digest_sources.h"
#include "operators/interaction_context.h"

#include <string>

namespace mmdm {
namespace gui {

class AppSession;
class TimelineSession;

//   借完由调用方接着填这个上下文剩下的格子（事务 / 恢复载荷 / …）。还没有会话（这个前端没有
//   时间轴）时那几格都空：算子自己的上下文规则照旧具名拒绝。
//
//   这一条只填"场景与约束图"那一半：它是**一条动作的实现内部**（摘要那两条路）借的，不是前端
//   借的 —— 那两条路各自带自己的摘要宿主视图（有窗口的会话与没有窗口的会话是两个适配器）。
void borrow_session_for_operator(const std::string& operator_name, TimelineSession* session,
                                 InteractionContext* ctx);

//   一次算子调用借的那份上下文**连同它指向的那几份存储**：上下文里那几格是指针，借条自己持有
//   它们，所以调用方拿到的那个引用里没有一格指向已经没了的临时对象。
class SessionBorrow {
public:
    //   session = 这个前端的会话对象（空 = 这个前端没有能动的会话）；host = 这个前端的宿主那一格
    //   （空 = 这一台没有窗口，要真窗口的算子据此具名拒绝）；surface = 谁在问（那四条前端的取值）。
    //   三样都是**这一次**调用的事实，借条自己不改它们。
    SessionBorrow(AppSession* session, mmdm::HostMarker* host, std::string surface);

    //   借这一次：算子的名字决定借哪一份数据（问的是算子自己那一列声明），"这一次带哪几格"也
    //   只有这一处说。返回的引用活到这张借条自己销毁。
    mmdm::InteractionContext& borrow(const std::string& operator_name);

private:
    AppSession* session_ = nullptr;
    mmdm::HostMarker* host_ = nullptr;
    std::string surface_;
    AppSessionDigests digests_;
    mmdm::BoneSelection selection_;
    mmdm::InteractionContext ctx_;
};

}  // namespace gui
}  // namespace mmdm
