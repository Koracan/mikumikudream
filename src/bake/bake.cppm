module;

#include <cstddef>
#include <string>
#include <vector>
#include <optional>

export module mmdm.bake;

import mmdm.types;
import mmdm.math;
import mmdm.persistent;
import mmdm.edit;
import mmdm.model;
import mmdm.eval;
import mmdm.physics;
import mmdm.vmd;

export namespace mmdm {

//   One key a bake writes, in the space the product carries it in: the frame, the key-space pair, and the four curve
//   bytes a per-frame run of keys derives for itself.
struct BakedKey {
    FrameIndex frame = 0;
    Vec3 pos;
    Quat rot;
    io::VmdBezier curve[4];
};

//   The curve bytes a run of per-frame keys derives: the tangents of the three position channels and the one angle
//   channel, quantized to the bytes a VMD holds. The read side (motion_sampler, mmd_tools) quantizes them the same way.
void derive_dense_curves(std::vector<BakedKey> &keys);

void fill_bone_key(io::VmdBoneKey &key, const std::string &name, const BakedKey &source);

}

export namespace mmdm {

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

//   One binding a product's keys were folded from: the row of the world's own table the node hung on and the bone of it.
//   The fold reads the world and needs neither, so these are kept only to say what the product no longer depends on.
struct FoldedBinding {
    std::size_t target_model = 0;
    BoneIndex target_bone = -1;
};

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
    //   Reads the model, the motion and the window once, and lays out the keys each bone takes.
    void prepare(const ModelAsset &model, const MotionValue &motion, long long seed, long long from, long long to);

    //   The keys one frame of the write window contributes, in the space the product carries them in. The bindings are
    //   the frame's own, read by the world this frame walked: a node listed as hanging there is folded into the space its
    //   own parent stands in, and the folded targets are kept for the manifest.
    void write_keys_of_frame(FrameIndex frame, const std::vector<LocalPose> &pose_of_frame,
                             const std::vector<BonePose> &published, const BindingChain &bindings, std::size_t model);

    //   The keys this plan has written so far, bone by bone, with the curve bytes of every per-frame run derived once.
    const std::vector<std::vector<BakedKey>> &keys();

    const std::vector<std::string> &ik_bone_names() const { return ik_bone_names_; }

    //   The bindings this product's keys were folded from, as the frames of the write window named them: empty for a
    //   product no binding reached.
    const std::vector<FoldedBinding> &folded_bindings() const { return folded_; }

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
        //   A bone the action hangs on a bone of another model at some frame: the pose its own keys cannot carry, because
        //   what moves it stands in another model's skeleton.
        bool external_parent = false;
        bool any() const {
            return physics_driver || physics_child || ik_link || after_physics || append || controller_chain ||
                   source_outside_window || external_parent;
        }
    };

    //   The binding one folded frame read, kept once: the manifest names each target once however many frames hung on it.
    void note_folded(const BindingBone &binding);

    const ModelAsset *model_ = nullptr;
    std::size_t bone_count_ = 0;
    long long seed_ = 0;
    std::vector<Vec3> rest_offset_;
    std::vector<DenseReasons> dense_;
    std::vector<std::string> ik_bone_names_;
    std::vector<int> source_track_;
    std::vector<BoneIndex> write_order_;
    std::vector<std::vector<WrittenAppend>> written_append_;
    std::vector<std::vector<BakedKey>> baked_;
    std::vector<FoldedBinding> folded_;
    bool curves_derived_ = false;
};

}

export namespace mmdm {

//   One row of the slice a bake walks: a model of the scene as the world reads it - the file its bones, bodies and
//   joints come from, the action that drives it, and the number the edit data carries. The action travels by copy (a
//   motion value is a persistent one, so the session cannot move it under the worker), the asset by its path: a parsed
//   model is not a value the caller can hand over, so the worker parses every row on its own thread.
struct BakeWorldRow {
    std::string asset_path;
    MotionValue motion;
    int model_identity = 0;
};

struct BakeRequest {
    //   The whole world this bake walks: one row per model of the scene, in model order. The bake writes the rows
    //   written_models names and collides all of them.
    std::vector<BakeWorldRow> world;
    //   The rows this batch writes, in product order: one product per entry, and the one walk carries all of them.
    std::vector<std::size_t> written_models;
    std::string output_dir;
    //   The name each product takes on where the caller installs it, one per written model in the same order; the
    //   manifest records the same name, so the two never disagree about which file the edit data describes. An empty
    //   entry means a name derived from that written model's own file.
    std::vector<std::string> product_names;
    std::string profile;
    std::string profile_sha256;
    std::optional<int> substeps;
    //   Three frames, never one: the seed is where the world is built and the walk begins, from/to are the window every
    //   product keeps, and the walk ends at to.
    std::optional<long long> seed;
    std::optional<long long> from;
    std::optional<long long> to;
    std::optional<Vec3> gravity;
    //   The pre-roll the world is seeded with and where those four cells came from, resolved by the caller that has both
    //   the edit data and the profile in hand: the bake reads them, it never resolves a second time.
    std::optional<ResolvedPreroll> preroll;
    std::string ground_truth;
    enum class Format { Vmd, Alembic };
    Format format = Format::Vmd;
    Switch physics = Switch::On;
    bool include_physics = true;
    bool stamp = false;
};

//   One extra file that travels with a product and lands in the same directory: the Alembic material library and its
//   textures. The role names it in the manifest outputs, the name is the file beside the product, and the path is where
//   the bake wrote it before the caller installs it.
struct BakedSidecar {
    std::string role;
    std::string name;
    std::string path;
};

//   What one written model's product owns: the file that landed for it and the manifest beside that file.
struct BakedProduct {
    std::string path;
    long long bytes = 0;
    std::string sha256;
    std::string manifest_path;
    std::vector<BakedSidecar> sidecars;
};

struct BakedBatch {
    bool ok = false;
    std::string problem;
    //   One product per written model, in the same order, and only when the batch is ok: a batch is all or nothing.
    std::vector<BakedProduct> products;
    //   What the world this batch was walked in carried: the models the bake could read out of the slice, and their
    //   rigid bodies. One walk, so these two belong to the batch and not to any one product.
    long long world_models = 0;
    long long world_rigid_bodies = 0;
};

BakedBatch bake_models(const BakeRequest &request);

}
