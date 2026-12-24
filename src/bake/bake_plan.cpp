module;

#include "core/bone_hierarchy.h"
#include <algorithm>
#include <numeric>
#include "io/vmd_file.h"
#include <cstddef>
#include <string>
#include <vector>
#include <optional>
#include <cstdint>
#include "core/evaluation_model_sources.h"
#include <memory>
#include <iterator>
#include <string_view>
#include <atomic>
#include <condition_variable>
#include <functional>
#include <mutex>
#include <thread>
#include "core/curve_eval.h"
#include "core/camera.h"
#include "core/gesture_override.h"
#include <utility>
#include "core/physics_stepper.h"
#include "core/pose_set.h"
#include <array>
#include <map>

module mmdm.bake;

import mmdm.types;
import mmdm.math;
import mmdm.eval;
import mmdm.cpu_render;
import mmdm.motion;

namespace mmdm {

void BakeKeyPlan::prepare(const ModelAsset &model, const MotionValue &motion, long long seed, long long from,
                          long long to) {
    model_ = &model;
    seed_ = seed;
    const Skeleton &skeleton = model.skeleton;
    const std::size_t bone_count = skeleton.bones.size();
    bone_count_ = bone_count;

    rest_offset_.assign(bone_count, Vec3{});
    for (std::size_t i = 0; i < bone_count; i++)
        rest_offset_[i] = bone_rest_offset(skeleton, static_cast<BoneIndex>(i));

    dense_.assign(bone_count, DenseReasons{});
    std::vector<char> host_physics_mode1(bone_count, 0);
    for (const RigidBody &body : model.rigid_bodies) {
        if (body.bone < 0 || static_cast<std::size_t>(body.bone) >= bone_count)
            continue;
        const std::size_t at = static_cast<std::size_t>(body.bone);
        if (body.mode == RigidBodyMode::Physics) {
            host_physics_mode1[at] = 1;
            dense_[at].physics_driver = true;
        } else if (body.mode == RigidBodyMode::PhysicsAndBone) {
            dense_[at].physics_driver = true;
        }
    }
    for (std::size_t i = 0; i < bone_count; i++) {
        const BoneIndex parent = skeleton.bones[i].parent;
        if (parent >= 0 && static_cast<std::size_t>(parent) < bone_count &&
            host_physics_mode1[static_cast<std::size_t>(parent)] != 0) {
            dense_[i].physics_child = true;
        }
    }
    std::vector<std::string> ik_bone_names;
    for (std::size_t i = 0; i < bone_count; i++) {
        const Bone &bone = skeleton.bones[i];
        if (bone.deform_after_physics)
            dense_[i].after_physics = true;
        const BoneAppend &append = bone.append;
        if (append.parent >= 0 && static_cast<std::size_t>(append.parent) < bone_count && !append.external &&
            (append.translation || append.orientation) && append.ratio != 0.0f) {
            dense_[i].append = true;
        }
        if (!bone.ik.enabled)
            continue;
        ik_bone_names.push_back(bone.name);
        for (const IkJointLimit &limit : bone.ik.joint_limits) {
            if (limit.bone >= 0 && static_cast<std::size_t>(limit.bone) < bone_count) {
                dense_[static_cast<std::size_t>(limit.bone)].ik_link = true;
            }
        }
    }
    //   The chains a controller drives, bone by bone, from the one plan the evaluator solves the same chains from: a
    //   chain whose goal carries no value on any frame drives nothing, so it adds no bone here -- which is what keeps a
    //   motion without a controller key baking to the bytes it baked to before the controller half existed.
    {
        IkChainPlan chain_plan;
        std::string chain_plan_problem;
        if (ik_plan_chains(skeleton, chain_plan, chain_plan_problem)) {
            const auto mark = [this](BoneIndex bone) {
                if (bone >= 0 && static_cast<std::size_t>(bone) < dense_.size())
                    dense_[static_cast<std::size_t>(bone)].controller_chain = true;
            };
            for (const GeneratedArmChain &arm : chain_plan.generated.chains) {
                if (!arm.usable)
                    continue;
                const ControllerTrackValue *track = find_controller_track(motion, arm.goal_controller);
                if (track == nullptr || !track->keyframes.last_frame().has_value())
                    continue;
                mark(arm.arm);
                mark(arm.elbow);
                for (const std::string &twist : arm.twist_names)
                    mark(skeleton.find(twist));
                //   The end bone's own local is the only cell a goal's rotation moves, and an identity one moves nothing:
                //   the same judgement the solve makes, asked once of every key the track carries.
                bool turns_the_end = false;
                track->keyframes.for_each([&turns_the_end](const BoneKeyframe &keyframe) {
                    const Quat own = quat_normalize(
                        Quat{keyframe.rotation.x, keyframe.rotation.y, keyframe.rotation.z, keyframe.rotation.w});
                    if (ik_turn_of_value(own, mat4_identity()).has)
                        turns_the_end = true;
                });
                if (turns_the_end)
                    mark(arm.wrist);
            }
        }
    }
    //   A bone the action hangs on a bone of another model at some frame carries an answer no source key holds: where it
    //   stands is another skeleton's. It is sampled like every other dense bone, and which frame hangs it on what is the
    //   world's own binding read, not this layout.
    motion.external_parent_tracks().for_each([this, &skeleton](const ExternalParentTrackValue &track) {
        const BoneIndex bone = skeleton.find(track.node_name);
        if (bone < 0 || static_cast<std::size_t>(bone) >= dense_.size())
            return;
        bool hangs_somewhere = false;
        track.keyframes.for_each([&hangs_somewhere](const ExternalParentKeyframe &record) {
            hangs_somewhere = hangs_somewhere || record.has_a_target();
        });
        DenseReasons &reason = dense_[static_cast<std::size_t>(bone)];
        if (!hangs_somewhere || reason.external_parent)
            return;
        reason.external_parent = true;
    });
    ik_bone_names_ = std::move(ik_bone_names);

    source_track_.assign(bone_count, -1);
    std::size_t track_at = 0;
    motion.bone_tracks().for_each([&](const BoneTrackValue &track) {
        const std::size_t t = track_at++;
        const BoneIndex bone = skeleton.find(track.bone_name);
        if (bone < 0)
            return;
        if (source_track_[static_cast<std::size_t>(bone)] < 0) {
            source_track_[static_cast<std::size_t>(bone)] = static_cast<int>(t);
        }
    });
    baked_.assign(bone_count, std::vector<BakedKey>{});
    for (std::size_t i = 0; i < bone_count; i++) {
        std::vector<BakedKey> &keys = baked_[i];
        if (dense_[i].any())
            continue;
        const int track = source_track_[i];
        if (track < 0 || motion.bone_tracks().at(static_cast<std::size_t>(track)).keyframes.empty())
            continue;
        const BoneTrackValue &source = motion.bone_tracks().at(static_cast<std::size_t>(track));
        if (a_key_lies_outside_window(source.keyframes, from, to)) {
            dense_[i].source_outside_window = true;
            continue;
        }
        source.keyframes.for_each([&keys](const BoneKeyframe &keyframe) {
            BakedKey key;
            key.frame = keyframe.frame;
            key.pos = keyframe.translation;
            key.rot = quat_normalize(
                Quat{keyframe.rotation.x, keyframe.rotation.y, keyframe.rotation.z, keyframe.rotation.w});
            key.curve[io::kVmdChannelX] = to_vmd_curve(keyframe.ix);
            key.curve[io::kVmdChannelY] = to_vmd_curve(keyframe.iy);
            key.curve[io::kVmdChannelZ] = to_vmd_curve(keyframe.iz);
            key.curve[io::kVmdChannelRotation] = to_vmd_curve(keyframe.irotation);
            keys.push_back(key);
        });
    }

    write_order_.resize(bone_count);
    std::iota(write_order_.begin(), write_order_.end(), 0);
    std::stable_sort(write_order_.begin(), write_order_.end(), [&skeleton](BoneIndex a, BoneIndex b) {
        return skeleton.bones[static_cast<std::size_t>(a)].deform_layer <
               skeleton.bones[static_cast<std::size_t>(b)].deform_layer;
    });
    written_append_.assign(bone_count, std::vector<WrittenAppend>{});
    const std::size_t walk_count = static_cast<std::size_t>(to - seed + 1);
    for (BoneIndex ordered : write_order_) {
        const std::size_t i = static_cast<std::size_t>(ordered);
        if (dense_[i].any() && eats_append(skeleton, i))
            written_append_[i].resize(walk_count);
    }
}

void BakeKeyPlan::write_keys_of_frame(FrameIndex frame, const std::vector<LocalPose> &pose_of_frame,
                                      const std::vector<BonePose> &published, const BindingChain &bindings,
                                      std::size_t model) {
    if (model_ == nullptr)
        return;
    const Skeleton &skeleton = model_->skeleton;
    const std::size_t bone_count = bone_count_;
    const std::size_t at = static_cast<std::size_t>(static_cast<long long>(frame) - seed_);
    const std::vector<int> &hangs = bindings.hanging_of_bone(model);
    for (BoneIndex ordered : write_order_) {
        const std::size_t i = static_cast<std::size_t>(ordered);
        if (!dense_[i].any())
            continue;
        const BoneAppend &append = skeleton.bones[i].append;
        const std::size_t append_parent = append.parent >= 0 ? static_cast<std::size_t>(append.parent) : 0;
        //   A dense parent writes one key per frame of the write window, so what says whether it holds this frame's
        //   key is how far its own keys reach: the write order can put this bone before its parent on the same frame.
        const bool parent_key_is_written = append.parent >= 0 && append_parent < bone_count &&
                                           dense_[append_parent].any() && baked_[append_parent].size() > at;
        const LocalPose &truth = pose_of_frame[i];
        BakedKey key;
        key.frame = frame;
        Vec3 local_translate = truth.translate;
        Quat local_rotate = truth.rotate;
        //   A bone a controller chain moves carries its answer in the published local, not in the animated cells: the
        //   half wrote the world the solver answered and the local that decomposes out of it, and the cells a key
        //   reads are the ones the FK pass filled. The two agree for a chain link and for a twist bone the chain
        //   turned with its parent, and differ for the end bone a goal's own rotation turned.
        if (dense_[i].controller_chain && i < published.size()) {
            const Mat4 &local = published[i].local;
            local_translate = Vec3{local.m[3], local.m[7], local.m[11]};
            local_rotate = quat_from_mat4(local);
        }
        //   A node that hangs on a bone of another model this frame writes the key that stands it where the world put it:
        //   the world moved into the space the node's own parent stands in, and then the same pair every other key goes
        //   through. That space already carries the rest offset of the node, so nothing is subtracted to find it here --
        //   the world the preview handed out is the one number this reads.
        const int hang = i < hangs.size() ? hangs[i] : -1;
        if (hang >= 0 && i < published.size()) {
            const BoneIndex own_parent = skeleton.bones[i].parent;
            const bool stands_under_a_parent = own_parent >= 0 && static_cast<std::size_t>(own_parent) < bone_count &&
                                               own_parent != static_cast<BoneIndex>(i) &&
                                               static_cast<std::size_t>(own_parent) < published.size();
            const Mat4 parent_world =
                stands_under_a_parent ? published[static_cast<std::size_t>(own_parent)].world : Mat4{};
            const Mat4 in_the_space_of_its_own_parent = mat4_mul(mat4_inverse_rigid(parent_world), published[i].world);
            local_translate = Vec3{in_the_space_of_its_own_parent.m[3], in_the_space_of_its_own_parent.m[7],
                                   in_the_space_of_its_own_parent.m[11]};
            local_rotate = quat_from_mat4(in_the_space_of_its_own_parent);
            const std::vector<BindingBone> &rows = bindings.hanging_bones(model);
            if (static_cast<std::size_t>(hang) < rows.size())
                note_folded(rows[static_cast<std::size_t>(hang)]);
        }
        Vec3 append_translate = truth.append_translate;
        Quat append_rotate = truth.append_rotate;
        if (parent_key_is_written) {
            const LocalPose &parent_truth = pose_of_frame[append_parent];
            AppendSourcePose source;
            source.anim_translate = baked_[append_parent][at].pos;
            source.anim_rotate = baked_[append_parent][at].rot;
            source.base_translate = parent_truth.base_translate;
            source.base_rotate = parent_truth.base_rotate;
            source.initial_translate = rest_offset_[append_parent];
            source.append_translate =
                written_append_[append_parent].empty() ? Vec3{} : written_append_[append_parent][at].translate;
            source.append_rotate =
                written_append_[append_parent].empty() ? Quat{} : written_append_[append_parent][at].rotate;
            source.ik_rotate = Quat{};
            source.parent_has_append = eats_append(skeleton, append_parent);
            source.parent_is_ik_link = dense_[append_parent].ik_link;
            append_translate = append_translate_from(source, append);
            append_rotate = append_rotate_from(source, append);
        }
        key.pos = key_space_translate(local_translate, truth.base_translate, append_translate);
        key.rot = key_space_rotation(local_rotate, append_rotate, truth.base_rotate);
        for (int channel = 0; channel < 4; channel++)
            key.curve[channel] = io::VmdBezier{};
        baked_[i].push_back(key);
        if (!written_append_[i].empty()) {
            written_append_[i][at].translate = append_translate;
            written_append_[i][at].rotate = append_rotate;
        }
    }
}

void BakeKeyPlan::note_folded(const BindingBone &binding) {
    for (const FoldedBinding &known : folded_) {
        if (known.target_model == binding.target_model && known.target_bone == binding.target_bone)
            return;
    }
    folded_.push_back(FoldedBinding{binding.target_model, binding.target_bone});
}

const std::vector<std::vector<BakedKey>> &BakeKeyPlan::keys() {
    if (!curves_derived_) {
        for (std::size_t b = 0; b < baked_.size(); b++) {
            if (dense_[b].any())
                derive_dense_curves(baked_[b]);
        }
        curves_derived_ = true;
    }
    return baked_;
}

}
