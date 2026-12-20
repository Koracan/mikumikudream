#include "operators/world_key.h"

#include "core/edit_values.h"
#include "core/external_parent.h"
#include "eval/motion_sampler.h"

#include <algorithm>
#include <string>
#include <vector>

namespace mmdm {
namespace values {

namespace {

void note_track(CanonicalBytes &bytes, const char *kind, const std::string &name, const Identity &keys) {
    bytes.text(std::string(kind));
    bytes.text(name);
    bytes.identity(keys);
}

}

Identity evaluation_world_reads(const EditData &edit, const PhysicsBoneSet &set) {
    CanonicalBytes bytes;
    for (std::size_t model = 0; model < edit.models(); model++) {
        const MotionValue *motion = edit.motion_of(model);
        if (motion == nullptr)
            continue;
        bytes.size(model);
        if (model < set.bones.size()) {
            for (const std::string &name : set.bones[model]) {
                if (const BoneTrackValue *track = bone_track_named(*motion, name))
                    note_track(bytes, "bone", name, track->keyframes.identity());
                if (const IkTrackValue *track = ik_track_named(*motion, name))
                    note_track(bytes, "ik", name, track->keyframes.identity());
            }
        }
        if (model < set.morphs.size()) {
            for (const std::string &name : set.morphs[model]) {
                if (const MorphTrackValue *track = morph_track_named(*motion, name))
                    note_track(bytes, "morph", name, track->keyframes.identity());
            }
        }
        if (model < set.controllers.size()) {
            for (const std::string &name : set.controllers[model]) {
                if (const ControllerTrackValue *track = controller_track_named(*motion, name))
                    note_track(bytes, "controller", name, track->keyframes.identity());
            }
        }
        //   A node of this model that hangs on a bone of another one is moved by no key of its own: where its record says
        //   it stands is where it stands, so another record is another world. The other side of the edge enters through the
        //   bone set, whose reach follows the edges into the model that carries the bone it hangs on.
        motion->external_parent_tracks().for_each([&](const ExternalParentTrackValue &track) {
            if (set.reaches(model, track.node_name))
                note_track(bytes, "external-parent", track.node_name, track.keyframes.identity());
        });
    }
    return merkle_identity("session.world-evaluation", nullptr, 0, bytes.value());
}

Identity physics_asset_content_identity(const ModelAsset &asset) {
    CanonicalBytes bytes;
    bytes.text(asset.name);
    bytes.size(asset.skeleton.bones.size());
    for (const Bone &bone : asset.skeleton.bones) {
        bytes.text(bone.name);
        bytes.i64(bone.parent);
        bytes.i64(bone.deform_layer);
        bytes.vec3(bone.origin);
        bytes.flag(bone.deform_after_physics);
        bytes.i64(bone.append.parent);
        bytes.f32(bone.append.ratio);
        bytes.flag(bone.append.translation);
        bytes.flag(bone.append.orientation);
        bytes.flag(bone.append.local);
        bytes.flag(bone.append.external);
        bytes.flag(bone.ik.enabled);
        bytes.i64(bone.ik.target);
        bytes.i64(bone.ik.iteration_count);
        bytes.f32(bone.ik.angle_limit);
        bytes.size(bone.ik.joint_limits.size());
        for (const IkJointLimit &limit : bone.ik.joint_limits) {
            bytes.i64(limit.bone);
            bytes.flag(limit.has_angle_limit);
            bytes.vec3(limit.lower_limit);
            bytes.vec3(limit.upper_limit);
        }
    }
    bytes.size(asset.rigid_bodies.size());
    for (const RigidBody &body : asset.rigid_bodies) {
        bytes.text(body.name);
        bytes.text(body.name_en);
        bytes.i64(body.bone);
        bytes.i64(body.collision_group);
        bytes.u64(body.collision_mask);
        bytes.i64(static_cast<long long>(body.shape));
        bytes.vec3(body.size);
        bytes.vec3(body.origin);
        bytes.vec3(body.orientation);
        bytes.f32(body.mass);
        bytes.f32(body.linear_damping);
        bytes.f32(body.angular_damping);
        bytes.f32(body.restitution);
        bytes.f32(body.friction);
        bytes.i64(static_cast<long long>(body.mode));
    }
    bytes.size(asset.joints.size());
    for (const Joint &joint : asset.joints) {
        bytes.text(joint.name);
        bytes.text(joint.name_en);
        bytes.i64(joint.rigid_body_a);
        bytes.i64(joint.rigid_body_b);
        bytes.vec3(joint.origin);
        bytes.vec3(joint.orientation);
        bytes.vec3(joint.linear_lower_limit);
        bytes.vec3(joint.linear_upper_limit);
        bytes.vec3(joint.angular_lower_limit);
        bytes.vec3(joint.angular_upper_limit);
        bytes.vec3(joint.linear_stiffness);
        bytes.vec3(joint.angular_stiffness);
        bytes.i64(static_cast<long long>(joint.type));
        bytes.i64(joint.type_byte);
    }
    bytes.size(asset.morphs.size());
    for (const Morph &morph : asset.morphs) {
        bytes.text(morph.name);
        bytes.i64(static_cast<long long>(morph.type));
        bytes.size(morph.bones.size());
        for (const MorphBoneOffset &offset : morph.bones) {
            bytes.i64(offset.bone);
            bytes.vec3(offset.translation);
            bytes.vec4(offset.orientation);
        }
        bytes.size(morph.groups.size());
        for (const MorphGroupOffset &group : morph.groups) {
            bytes.i64(group.morph);
            bytes.f32(group.weight);
        }
        bytes.size(morph.materials.size());
        for (const MorphMaterialOffset &offset : morph.materials) {
            bytes.i64(offset.material);
            bytes.i64(offset.operation);
            bytes.vec3(offset.ambient);
            bytes.vec3(offset.diffuse);
            bytes.vec3(offset.specular);
            bytes.vec3(offset.edge_color);
            bytes.f32(offset.diffuse_opacity);
            bytes.f32(offset.specular_power);
            bytes.f32(offset.edge_opacity);
            bytes.f32(offset.edge_size);
            bytes.vec4(offset.texture_blend);
            bytes.vec4(offset.sphere_blend);
            bytes.vec4(offset.toon_blend);
        }
    }
    bytes.size(asset.materials.size());
    for (const Material &material : asset.materials) {
        bytes.vec4(material.diffuse);
        bytes.vec3(material.ambient);
        bytes.vec3(material.specular);
        bytes.f32(material.specular_power);
    }
    return merkle_identity("physics.asset-content", nullptr, 0, bytes.value());
}

Identity physics_configuration_identity(const PhysicsProfile &profile, int substeps, bool physics_enabled,
                                        const Vec3 &gravity, FrameIndex seed_frame,
                                        const PhysicsPrerollSettings &preroll,
                                        const std::vector<EvaluationModelSource> &models) {
    CanonicalBytes bytes;
    bytes.flag(physics_enabled);
    bytes.f32(profile.frame_rate);
    bytes.i64(substeps > 0 ? substeps : 1);
    bytes.i64(profile.solver.iterations);
    bytes.flag(profile.solver.split_impulse);
    bytes.f32(profile.solver.split_impulse_penetration_threshold);
    bytes.f32(profile.erp);
    bytes.f32(profile.erp2);
    bytes.f32(profile.sleeping.linear_threshold);
    bytes.f32(profile.sleeping.angular_threshold_deg);
    bytes.flag(profile.sleeping.disable_deactivation);
    bytes.flag(profile.additional_damping.enabled);
    bytes.f32(profile.additional_damping.factor);
    bytes.f32(profile.additional_damping.linear_threshold_sqr);
    bytes.f32(profile.additional_damping.angular_threshold_sqr);
    bytes.flag(profile.joints.disable_collisions_between_linked_bodies);
    bytes.vec3(gravity);
    bytes.i64(seed_frame);
    bytes.i64(static_cast<long long>(preroll.seed));
    bytes.i64(preroll.blend_steps_in_effect());
    bytes.i64(preroll.hold_steps);
    bytes.u64(preroll.curve.x1);
    bytes.u64(preroll.curve.y1);
    bytes.u64(preroll.curve.x2);
    bytes.u64(preroll.curve.y2);
    bytes.size(models.size());
    for (const EvaluationModelSource &source : models) {
        bytes.i64(source.model_identity);
        bytes.flag(source.asset != nullptr);
        if (source.asset != nullptr)
            bytes.identity(physics_asset_content_identity(*source.asset));
    }
    return merkle_identity("physics.configuration", nullptr, 0, bytes.value());
}

Identity physics_frame_input_identity(const std::vector<EvaluationModelSource> &models, FrameIndex frame,
                                      const GestureOverride &candidate) {
    CanonicalBytes bytes;
    bytes.i64(frame);
    bytes.size(models.size());
    for (const EvaluationModelSource &source : models) {
        const bool has_asset = source.asset != nullptr;
        const bool has_motion = source.motion != nullptr;
        bytes.i64(source.model_identity);
        bytes.flag(has_asset);
        bytes.flag(has_motion);
        if (!has_asset || !has_motion)
            continue;
        const ModelAsset &asset = *source.asset;
        const MotionValue &motion = *source.motion;
        const bool mine = candidate.belongs_to(source.model_identity);
        MotionSampler sampler(asset, motion);
        sampler.hold_curves(candidate.curves_for(source.model_identity));
        SampledMotion sampled;
        sampler.sample(frame, sampled);
        if (mine) {
            for (const GestureOverrideMorph &entry : candidate.morphs) {
                if (!entry.holds())
                    continue;
                for (std::size_t morph = 0; morph < asset.morphs.size(); morph++) {
                    if (asset.morphs[morph].name == entry.name) {
                        sampled.morph_weights[morph] = entry.weight;
                        break;
                    }
                }
            }
        }
        bytes.size(sampled.morph_weights.size());
        for (const float weight : sampled.morph_weights)
            bytes.f32(weight);
        const std::size_t bone_count = asset.skeleton.bones.size();
        std::vector<Vec3> anim_translate(bone_count);
        std::vector<Quat> anim_rotate(bone_count);
        for (std::size_t bone = 0; bone < bone_count; bone++) {
            const SampledBoneMotion &sampled_bone = sampled.bones[bone];
            anim_translate[bone] = sampled_bone.has_keys ? sampled_bone.translate : Vec3{};
            anim_rotate[bone] = sampled_bone.has_keys ? sampled_bone.rotate : Quat{};
        }
        if (mine) {
            for (const GestureOverrideBone &entry : candidate.bones) {
                if (!entry.holds() || entry.bone < 0 || static_cast<std::size_t>(entry.bone) >= bone_count)
                    continue;
                const std::size_t bone = static_cast<std::size_t>(entry.bone);
                if (entry.has_translation)
                    anim_translate[bone] = entry.translation;
                if (entry.has_rotation)
                    anim_rotate[bone] = entry.rotation;
            }
        }
        bytes.size(bone_count);
        for (std::size_t bone = 0; bone < bone_count; bone++) {
            bytes.vec3(anim_translate[bone]);
            bytes.vec4(Vec4{anim_rotate[bone].x, anim_rotate[bone].y, anim_rotate[bone].z, anim_rotate[bone].w});
        }
        bytes.size(sampled.ik.enabled.size());
        for (const char enabled : sampled.ik.enabled)
            bytes.flag(enabled != 0);
        struct ControllerEntry {
            std::string name;
            bool has_any_key = false;
            Vec3 offset;
            Quat rotation;
        };
        std::vector<ControllerEntry> controllers;
        motion.controller_tracks().for_each([&](const ControllerTrackValue &track) {
            if (track.keyframes.empty() || asset.skeleton.find(track.name) >= 0)
                return;
            SampledController value;
            sample_controller_track(motion, track.name, frame, &value, sampler.curves_of(track.name));
            ControllerEntry entry;
            entry.name = track.name;
            entry.has_any_key = track.keyframes.last_frame().has_value();
            entry.offset = value.offset;
            entry.rotation = Quat{value.rotation.x, value.rotation.y, value.rotation.z, value.rotation.w};
            if (mine) {
                if (const GestureOverrideController *held = candidate.controller_at(track.name);
                    held != nullptr && held->holds()) {
                    if (held->has_position)
                        entry.offset = held->position;
                    if (held->has_rotation)
                        entry.rotation = held->rotation;
                }
            }
            controllers.push_back(entry);
        });
        if (mine) {
            for (const GestureOverrideController &held : candidate.controllers) {
                if (!held.holds() || asset.skeleton.find(held.name) >= 0)
                    continue;
                bool present = false;
                for (const ControllerEntry &entry : controllers) {
                    if (entry.name == held.name) {
                        present = true;
                        break;
                    }
                }
                if (present)
                    continue;
                ControllerEntry entry;
                entry.name = held.name;
                if (held.has_position)
                    entry.offset = held.position;
                if (held.has_rotation)
                    entry.rotation = held.rotation;
                controllers.push_back(entry);
            }
        }
        std::sort(controllers.begin(), controllers.end(),
                  [](const ControllerEntry &one, const ControllerEntry &other) { return one.name < other.name; });
        bytes.size(controllers.size());
        for (const ControllerEntry &entry : controllers) {
            bytes.text(entry.name);
            bytes.flag(entry.has_any_key);
            bytes.vec3(entry.offset);
            bytes.vec4(Vec4{entry.rotation.x, entry.rotation.y, entry.rotation.z, entry.rotation.w});
        }
        struct BindingEntry {
            std::string node;
            int target_model = 0;
            std::string target_bone;
        };
        std::vector<BindingEntry> bindings;
        motion.external_parent_tracks().for_each([&](const ExternalParentTrackValue &track) {
            const ExternalParentReading at = external_parent_at(track, frame);
            if (!at.bound)
                return;
            bindings.push_back(BindingEntry{track.node_name, at.target_model, at.target_bone});
        });
        std::sort(bindings.begin(), bindings.end(),
                  [](const BindingEntry &one, const BindingEntry &other) { return one.node < other.node; });
        bytes.size(bindings.size());
        for (const BindingEntry &entry : bindings) {
            bytes.text(entry.node);
            bytes.i64(entry.target_model);
            bytes.text(entry.target_bone);
        }
    }
    return merkle_identity("physics.frame-input", nullptr, 0, bytes.value());
}

Identity physics_prefix_extend(const Identity &prefix_before, FrameIndex frame, const Identity &frame_input) {
    CanonicalBytes payload;
    payload.i64(frame);
    const Identity children[2] = {prefix_before, frame_input};
    return merkle_identity("physics.prefix", children, 2, payload.value());
}

}
}
