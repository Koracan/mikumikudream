#pragma once

#include "core/digest_sources.h"
#include "core/edit_data.h"
#include "core/edit_delta.h"
#include "core/edit_payloads.h"
#include "core/model_asset.h"
#include "core/viewport_site.h"
#include "operators/the_edit.h"

#include <cstddef>
#include <string>
#include <vector>

namespace mmdm {

struct IkConstraintGraph;
namespace session {
struct AppVerdict;
struct GizmoGesture;
class View;
}

struct OperatorResult;
struct OperatorScopeReport;

//  会话在算子层的那一面：一次调用做了什么，由算子告诉会话。借条从会话借出来，于是它手上这一格一定在，
//  谁也不必问"有没有会话"。
struct Session {
    virtual ~Session() = default;
    virtual void note_what_this_call_did(const std::string &command, const OperatorResult &answer) {
        (void)command;
        (void)answer;
    }
    //  换一份会话才长一格的号：口把它记进每一次调用的事件（调用前后各一次），算子层不另记一份。
    virtual long long session_generation() const { return 0; }
    //  这条调用走完了：它留下的派生量在这一处结算一次（带预算的存储会在这一下丢几格）。只读的那一半
    //  也留派生量，所以两头都说，与读写无关。
    virtual void the_call_ended() {}
};

//  一次调用写下的那一份新的编辑数据落在哪儿：口把答案里的那一份交给它，谁持有会话谁实现它。它不在借条上 ——
//  实现体拿不到它，于是"在一条只读的调用里写编辑数据"仍然是写不出来的一句话。
class LandTheEdit {
  public:
    virtual ~LandTheEdit() = default;
    //   The one place an edit lands: the new value and this edit's delta. It moves the value and notes the delta as
    //   written; it makes no history cell (the checkpoint does, at the close of the outermost scope), and an undo or a
    //   redo lands a value without noting one.
    virtual void take_the_edit(EditData edit, const EditDelta &delta) = 0;
};

//  借条的只读视图：一条只读的算子收到的就是这一份。可写场景、可写约束图、撤销栈与可写的那一份会话都不在
//  这个类型上，所以"在一次只读调用里写场景、写会话"不是一句纪律，是写不出来的一句话。
struct ReadingContext {
    explicit ReadingContext(const Session &the_session) : session(the_session) {}

    const Session &session;
    //  宿主那一格"上一句判词"：由铺这张借条的那一方填上（SessionBorrow），一次调用收尾时往那里写。
    //  库里自己铺的那些借条（写回缝落一笔写用的）上没有它：它们从不收尾一条调用。
    session::AppVerdict *verdict = nullptr;

    //   The edit data this call reads, and the derived quantities it may read: the parsed asset of every model
    //   position, the pose table, and the parsed graph of the model this call names. None of them is writable here.
    const EditData *edit = nullptr;
    //   The view this call reads: the cursor, the selection, the candidate pose, the preview, the editor camera,
    //   the panels and the display switches. None of it is writable here either.
    const session::View *view = nullptr;
    std::vector<const ModelAsset *> assets;
    const IkConstraintGraph *ik_graph_read = nullptr;
    std::size_t active_model = 0;
    const BoneKeyRestore *restore = nullptr;
    const MorphKeyRestore *morph_restore = nullptr;
    DigestSources *digest_sources = nullptr;
    std::string surface;
    //  这一次调用的现场（装配、拾取相机、平移算术读它）：由借出会话的那一方在借条构造那一处落下来。
    ViewportSite viewport;
    //  这一次调用带着的手势现场：它属于调用者，会话一个字节都不留。只读的那一半也读它（像素、算到的那一帧）。
    session::GizmoGesture *gesture = nullptr;
};

//  会改会话的调用借到的那一份：只读的那一半原样在里面（组合，不是继承），多出来的这一格就是可写的那一份会话。
//  两个名字各说一件事：read 是这一次调用读得到的东西，session 是它写得进去的那一份。只读的那一半造不出它，
//  于是"从一张只读的借条变成一张可写的借条"没有一条路。
struct WritingContext {
    explicit WritingContext(Session &the_session) : read(the_session), session(the_session) {}

    ReadingContext read;
    Session &session;
};

}
