#pragma once

#include "core/edit_data.h"
#include "core/edit_delta.h"
#include "core/model_asset.h"
#include "core/pose_set.h"

#include <cstddef>
#include <string>
#include <vector>

namespace mmdm {

enum class BoneKeyEditKind { Set, Delete };

struct BoneKeyEdit {
    std::size_t model = 0;
    std::string bone;
    FrameIndex frame = 0;
    bool has_translation = false;
    Vec3 translation;
    bool has_rotation = false;
    Vec4 rotation; // 四元数 (x,y,z,w) 与 VMD 文件同序：原样写入，不静默归一化。
};

// 一个形态键的一笔：这一次写下去的是哪一个形态、哪一帧，以及这一帧原来有没有键、值是多少。
struct MorphKeyEdit {
    std::size_t model = 0;
    std::string morph;
    FrameIndex frame = 0;
    float weight = 0.0f;
};

struct BoneKeyRestore {
    std::size_t model = 0;
    std::string bone;
    FrameIndex frame = 0;
    bool record_present = false;
    BoneKeyframe record;
    bool drop_track_if_empty = false;
};

struct MorphKeyRestore {
    std::size_t model = 0;
    std::string morph;
    FrameIndex frame = 0;
    bool record_present = false;
    MorphKeyframe record;
    bool drop_track_if_empty = false;
};

struct IkConstraintGraph;
namespace session {
struct GizmoGesture;
class View;
}

struct DigestSources {
    virtual ~DigestSources() = default;
    virtual int current_frame() const = 0;
    virtual int start_frame() const = 0;
    virtual std::string preview() const = 0;
    virtual bool edit_data(std::string *hex, std::string *problem) = 0;
    virtual bool viewport_batch(std::string *hex, std::string *problem) = 0;
    virtual bool one_frame(int frame, std::string *hex, std::string *problem) = 0;
};

struct OperatorResult;
struct OperatorScopeReport;

//  这一次调用的现场：画它的那块画布有多大。它不是会话的一格 —— 同一份会话可以被两个不同尺寸问，
//  两次调用各答各的。
struct ViewportSite {
    int width = 0;
    int height = 0;

    bool known() const { return width > 0 && height > 0; }
    //  没有像素时它是 0（谁也没有交像素），不是一个默认比例：0 由读者点名拒绝。
    float aspect() const { return known() ? static_cast<float>(width) / static_cast<float>(height) : 0.0f; }
};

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
    //  一条带着写那一半的调用开合一层撤销手势：撤销栈是会话的，口只在这条调用的两头说一声。
    virtual void begin_an_edit_gesture(const std::string &) {}
    virtual void end_an_edit_gesture() {}
    //  这条调用走完了：它留下的派生量在这一处结算一次（带预算的存储会在这一下丢几格）。只读的那一半
    //  也留派生量，所以两头都说，与读写无关。
    virtual void the_call_ended() {}
    //   The one place an edit lands: a write door handed over the new value and this edit's delta, and the session
    //   keeps the value. A call inside an edit gesture hands the delta to the undo history; an undo, which runs so
    //   that the entry it belongs to is the one being undone, records nothing.
    virtual void take_the_edit(EditData edit, const EditDelta &delta) = 0;
};

//  借条的只读视图：一条只读的算子收到的就是这一份。可写场景、可写约束图、撤销栈与可写的那一份会话都不在
//  这个类型上，所以"在一次只读调用里写场景、写会话"不是一句纪律，是写不出来的一句话。
struct ReadingContext {
    explicit ReadingContext(const Session &the_session) : session(the_session) {}

    const Session &session;

    //   The edit data this call reads, and the derived quantities it may read: the parsed asset of every model
    //   position, the pose table, and the parsed graph of the model this call names. None of them is writable here.
    const EditData *edit = nullptr;
    //   The view this call reads: the cursor, the selection, the candidate pose, the preview, the editor camera,
    //   the panels and the display switches. None of it is writable here either.
    const session::View *view = nullptr;
    std::vector<const ModelAsset *> assets;
    PoseSet *poses = nullptr;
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
