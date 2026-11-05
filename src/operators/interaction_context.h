#pragma once

#include "core/scene.h"

#include <cstddef>
#include <string>
#include <vector>

namespace mmdm {

struct BoneSelection {
    std::size_t model = 0;
    std::vector<BoneIndex> bones;
};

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

struct MorphKeyDelta {
    std::size_t model = 0;
    std::string morph;
    FrameIndex frame = 0;
    bool track_created = false;
    bool had_key = false;
    bool has_key = false;
    MorphKeyframe before;
    MorphKeyframe after;
};

enum class EditDeltaKind {
    BoneKey,
    IkGraph,
    ControllerKeys,
    IkSwitch,
    MorphKey,
    ModelAppend,
    ModelRemove,
    ModelMove,
    CameraKey
};

//   场景的镜头轨上一条键的一笔：哪一帧、它在轨道上的第几个、这一帧原来有没有键、那一条键与写下去的这一条
//   （整键，含六条曲线）。它没有模型维度 —— 镜头轨属于场景，一份场景一条。位置也记下来，因为工程文件按轨道
//   顺序写盘：撤销放回去的必须是原来那一个位置上的那一条。
struct CameraKeyDelta {
    FrameIndex frame = 0;
    std::size_t index = 0;
    bool had_key = false;
    bool has_key = false;
    CameraKeyframe before;
    CameraKeyframe after;
};

struct BoneKeyDelta {
    std::size_t model = 0;
    std::string bone;
    FrameIndex frame = 0;
    bool track_created = false;
    bool had_key = false;
    bool has_key = false;
    BoneKeyframe before;
    BoneKeyframe after;
};

// 非骨控制器的一笔：轨道在不在（以及它在父骨空间里捕获的那一份形状）与这一帧有没有键，两头都记下来。
// frame < 0 = 这一笔只说了轨道的存在与形状（生成出来的控制器就是这样，它不写任何键）。
struct ControllerKeyDelta {
    std::size_t model = 0;
    std::string name;
    bool had_track = false;
    bool has_track = true;
    std::string parent_bone_before;
    std::string parent_bone_after;
    Vec3 rest_before;
    Vec3 rest_after;
    FrameIndex frame = -1;
    bool had_key = false;
    bool has_key = false;
    ControllerKeyframe before;
    ControllerKeyframe after;
    // 整条轨道被丢掉的那一笔（同名轨道让位给骨键）：丢掉的那些键也进这笔账，撤销时才真的是原来那一份。
    std::vector<ControllerKeyframe> keys_before;
};

// 一条模型自带 IK 开关的一笔：这一帧那条骨原来有没有开关记录、值是什么，两头都记下来。
struct IkSwitchDelta {
    std::size_t model = 0;
    std::string bone;
    FrameIndex frame = 0;
    bool track_created = false;
    bool had_key = false;
    bool has_key = false;
    IkKeyframe before;
    IkKeyframe after;
};

// 一个模型进场景的那一笔：撤销就是按这一笔记下的下标把它拿掉，重做是把它原样放回来。
struct ModelAppendDelta {
    std::size_t index = 0;
    ModelInstance model;
};

// 一个模型出场景的那一笔：它原来站在哪一个下标，以及出门时带走的全部东西（实例本身：身份、动作、形态权重、
// 变换；它在工程文件里那一段的 reference 与动作来源；它自己那一张约束图）。撤销按这份记录原样放回原处。
struct ModelRemoveDelta {
    std::size_t index = 0;
    ModelInstance model;
    //   这一份在工程文件里有自己那一段吗（追加进来的那一份没有：它的 reference 是空的，不是"文件里那一段是空的"）。
    bool had_project_record = false;
    bool had_graph_slot = false;
    std::string reference;
    std::string motion_source;
    std::string graph_text;
    std::string graph_source;
    std::string graph_origin;
};

//   一次重排的一笔：哪一份实例（按身份认，位置只说它原先站在哪儿）从哪个位置挪到了哪个位置。两个位置都记下来，
//   所以撤销不必回到那一份场景去问它原来在哪儿：把这一份从 to 挪回 from 就是原来那一个顺序。
struct ModelMoveDelta {
    int identity = 0;
    std::size_t from = 0;
    std::size_t to = 0;
};

struct IkGraphDelta {
    std::size_t model = 0;
    std::string source_before;
    std::string source_after;
    std::string origin_before;
    std::string origin_after;
    std::string graph_before;
    std::string graph_after;
};

struct EditDelta {
    EditDeltaKind kind = EditDeltaKind::BoneKey;
    BoneKeyDelta bone;
    IkGraphDelta graph_image;
    ControllerKeyDelta controller;
    IkSwitchDelta ik_switch;
    MorphKeyDelta morph;
    ModelAppendDelta model_append;
    ModelRemoveDelta model_remove;
    ModelMoveDelta model_move;
    CameraKeyDelta camera;
};

class EditJournal {
  public:
    virtual ~EditJournal() = default;
    virtual void record(const EditDelta &delta) = 0;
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
class WindowSide;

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
    //  这一笔动的是场景自己的镜头轨：镜头不驱动任何一根骨，物理世界那一格因此答"碰不到"。
    virtual void note_the_camera_track_edit(FrameIndex) {}
    //  最外层作用域收尾：这一段写过会话时，会话自己重算一次派生格。
    virtual void note_the_scope_closed(const OperatorScopeReport &) {}
};

//  借条的只读视图：一条只读的算子收到的就是这一份。可写场景、可写约束图、撤销栈与可写的那一份会话都不在
//  这个类型上，所以"在一次只读调用里写场景、写会话"不是一句纪律，是写不出来的一句话。
struct ReadingContext {
    explicit ReadingContext(const Session &the_session) : session(the_session) {}

    const Session &session;

    const Scene *scene_read = nullptr;
    const IkConstraintGraph *ik_graph_read = nullptr;
    std::size_t active_model = 0;
    FrameIndex frame = 0;
    const BoneSelection *selection = nullptr;
    const BoneKeyRestore *restore = nullptr;
    const MorphKeyRestore *morph_restore = nullptr;
    DigestSources *digest_sources = nullptr;
    std::string surface;
    //  这一次调用的现场（装配、拾取相机、平移算术读它）：由借出会话的那一方在借条构造那一处落下来。
    ViewportSite viewport;
    mmdm::WindowSide *window = nullptr;
};

//  会改会话的调用借到的那一份：借条上多出来的这一层。它只交给这一条算子的那一半实现，
//  而这一层在会话上只在一次撤销手势里成立（空手势不压栈）。可写的那一份会话只在这里。
struct InteractionContext : ReadingContext {
    explicit InteractionContext(Session &the_session) : ReadingContext(the_session), writable_session(the_session) {}

    Session &writable_session;

    Scene *scene = nullptr;
    IkConstraintGraph *ik_graph = nullptr;
    EditJournal *journal = nullptr;
};

}
