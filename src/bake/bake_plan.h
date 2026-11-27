#pragma once

#include "bake/bake_keys.h"
#include "core/edit_values.h"
#include "core/key_types.h"
#include "core/math.h"
#include "core/model_asset.h"
#include "eval/skeleton_evaluator.h"

#include <cstddef>
#include <functional>
#include <string>
#include <string_view>
#include <vector>

namespace mmdm {

//   One bone's pose at one frame, in the six cells a key is written from: the pair the evaluator animated and the
//   append pair the world settled with.
struct LocalPose {
    Vec3 translate;
    Quat rotate;
    Vec3 base_translate;
    Quat base_rotate;
    Vec3 append_translate;
    Quat append_rotate;
};

//   One line of the bake's own log, said by the model that knows it: the batch adds which model it was.
using BakeLog = std::function<void(std::string_view)>;

//   Whether a track carries a key the write window does not hold. One track's records stand in frame order, so its
//   first and its last are the only two that can lie outside.
template <class T> bool a_key_lies_outside_window(const PersistentKeyMap<T> &keys, long long from, long long to) {
    const std::optional<FrameIndex> first = keys.first_frame();
    const std::optional<FrameIndex> last = keys.last_frame();
    if (!first.has_value() || !last.has_value())
        return false;
    return static_cast<long long>(*first) < from || static_cast<long long>(*last) > to;
}

//   What one written model's keys are written from, and the keys it has written so far. A bake claims one per product
//   it names: the walk hands every frame to all of them at once, so how many products a batch carries changes what is
//   kept, never how often the world is walked.
class BakeKeyPlan {
  public:
    //   Reads the model, the motion and the window once, and says what the layout costs (the bones that need a key on
    //   every frame, the ones that keep the source motion's sparse keys, and the controller chains that drive either).
    void prepare(const ModelAsset &model, const MotionValue &motion, long long seed, long long from, long long to,
                 const BakeLog &info, const BakeLog &warn);

    //   The keys one frame of the write window contributes, in the space the product carries them in.
    void write_keys_of_frame(FrameIndex frame, const std::vector<LocalPose> &pose_of_frame,
                             const std::vector<BonePose> &published);

    //   The keys this plan has written so far, bone by bone, with the curve bytes of every per-frame run derived once.
    const std::vector<std::vector<BakedKey>> &keys();

    const std::vector<std::string> &ik_bone_names() const { return ik_bone_names_; }

  private:
    struct WrittenAppend {
        Vec3 translate;
        Quat rotate;
    };

    struct DenseReasons {
        bool physics_driver = false;
        bool physics_child = false;
        bool ik_link = false;
        bool after_physics = false;
        bool append = false;
        //   A bone one of this model's controller-driven chains moves: the chain's links, the twist bones between them,
        //   and the end bone when the goal's own value turns it. The plan says which bones those are, and the half solves
        //   the chain on the pose this frame shows, so the bone has an answer for every frame its own keys cannot carry.
        bool controller_chain = false;
        //   A bone that would otherwise keep its own keys, except that a source key lies outside the write window: the
        //   window would then cut the curve that key bends, so this bone's frames are sampled instead.
        bool source_outside_window = false;
        bool any() const {
            return physics_driver || physics_child || ik_link || after_physics || append || controller_chain ||
                   source_outside_window;
        }
    };

    const ModelAsset *model_ = nullptr;
    std::size_t bone_count_ = 0;
    long long seed_ = 0;
    std::vector<Vec3> rest_offset_;
    std::vector<DenseReasons> dense_;
    std::vector<std::string> ik_bone_names_;
    std::vector<int> source_track_;
    std::vector<BoneIndex> write_order_;
    std::vector<std::vector<WrittenAppend>> written_append_;
    std::vector<char> written_;
    std::vector<std::vector<BakedKey>> baked_;
    bool curves_derived_ = false;
};

}
