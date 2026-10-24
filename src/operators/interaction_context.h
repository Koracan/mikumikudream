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

enum class EditDeltaKind { BoneKey, IkTakeover, IkGraph };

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

struct IkTakeoverDelta {
    std::size_t model = 0;
    FrameIndex frame = 0;
    std::string chain;
    bool had_mark = false;
    bool has_mark = false;
    std::string graph_before;
    std::string graph_after;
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
    IkTakeoverDelta graph;
    IkGraphDelta graph_image;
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

struct IkTakeoverRestore {
    std::size_t model = 0;
    FrameIndex frame = 0;
    std::string chain;
    std::string graph_text;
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

struct SessionMarker {
  public:
    //   一次调用做了什么，由算子告诉会话：借了会话写回编辑数据的算子（motion_set_key 那一族）没有别的
    //   地方落账，而"一次调用一行账"的判词在窗口那一处唯一的调用点上数它。不借会话的调用什么都不做。
    virtual void note_what_this_call_did(const std::string &command, const OperatorResult &answer) {
        (void)command;
        (void)answer;
    }

  protected:
    SessionMarker() = default;
    ~SessionMarker() = default;
};

struct HostMarker {
  protected:
    HostMarker() = default;
    ~HostMarker() = default;
};

struct InteractionContext {
    Scene *scene = nullptr;
    const Scene *scene_read = nullptr;
    std::size_t active_model = 0;
    FrameIndex frame = 0;
    EditJournal *journal = nullptr;
    const BoneSelection *selection = nullptr;
    IkConstraintGraph *ik_graph = nullptr;
    const IkConstraintGraph *ik_graph_read = nullptr;

    const BoneKeyRestore *restore = nullptr;

    const IkTakeoverRestore *takeover_restore = nullptr;

    DigestSources *digest_sources = nullptr;

    SessionMarker *session = nullptr;
    HostMarker *host = nullptr;
    std::string surface;
};

}
