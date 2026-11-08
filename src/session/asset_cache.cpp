#include "session/asset_cache.h"

#include "core/env.h"

#include <cstring>
#include <utility>

namespace mmdm {
namespace session {

std::string ParsedAssetCache::key_of(std::size_t asset_id) const {
    for (const Slot &slot : slots_) {
        if (slot.asset->id == asset_id)
            return slot.key_text;
    }
    return std::string();
}

std::shared_ptr<const ModelAsset> ParsedAssetCache::asset_for(const AssetKey &key, std::string *error,
                                                              LoadStats *stats) {
    if (error != nullptr)
        error->clear();
    for (const Slot &slot : slots_) {
        if (!slot.key.same_as(key))
            continue;
        hits_++;
        return slot.asset;
    }
    auto parsed = std::make_shared<ModelAsset>();
    std::string problem;
    if (!load_model_asset(key, *parsed, problem, stats)) {
        if (error != nullptr)
            *error = problem;
        return nullptr;
    }
    parsed->id = ++id_cursor_;
    parses_++;
    Slot slot;
    slot.key = key;
    slot.key_text = key.text();
    slot.asset = parsed;
    slots_.push_back(std::move(slot));
    return parsed;
}

std::size_t asset_bytes(const ModelAsset &asset) {
    std::size_t total = asset.source_bytes.size();
    total += asset.skeleton.bones.size() * sizeof(Bone);
    total += asset.vertices.size() * sizeof(Vertex);
    total += asset.indices.size() * sizeof(std::uint32_t);
    total += asset.additional_uvs.size() * sizeof(Vec4);
    total += asset.materials.size() * sizeof(Material);
    total += asset.morphs.size() * sizeof(Morph);
    total += asset.display_frames.size() * sizeof(DisplayFrame);
    total += asset.rigid_bodies.size() * sizeof(RigidBody);
    total += asset.joints.size() * sizeof(Joint);
    total += asset.soft_bodies.size() * sizeof(SoftBody);
    for (const Texture &texture : asset.textures)
        total += texture.path.size();
    for (const SceneWarning &warning : asset.warnings)
        total += warning.code.size() + warning.message.size();
    for (const Bone &bone : asset.skeleton.bones)
        total += bone.name.size() + bone.name_en.size();
    for (const Morph &morph : asset.morphs)
        total += morph.name.size() + morph.name_en.size();
    total += asset.name.size() + asset.name_en.size() + asset.comment.size() + asset.comment_en.size();
    total += asset.format.size();
    return total;
}

std::size_t instance_bytes(const ModelInstance &instance) {
    const MotionValue &motion = instance.motion;
    std::size_t total = 0;
    motion.bone_tracks().for_each([&total](const BoneTrackValue &track) {
        total += track.bone_name.size() + track.keyframes.size() * sizeof(BoneKeyframe);
    });
    motion.morph_tracks().for_each([&total](const MorphTrackValue &track) {
        total += track.morph_name.size() + track.keyframes.size() * sizeof(MorphKeyframe);
    });
    motion.ik_tracks().for_each([&total](const IkTrackValue &track) {
        total += track.bone_name.size() + track.keyframes.size() * sizeof(IkKeyframe);
    });
    motion.controller_tracks().for_each([&total](const ControllerTrackValue &track) {
        total += track.name.size() + track.keyframes.size() * sizeof(ControllerKeyframe);
    });
    total += motion.raw_model_name_field().size();
    total += instance.name.size() + instance.name_en.size() + instance.comment.size() + instance.comment_en.size();
    total += instance.source_path.size() + instance.motion_source.size() + instance.format.size();
    for (const SceneWarning &warning : instance.warnings)
        total += warning.code.size() + warning.message.size();
    return total;
}

AssetByteAccount asset_bytes_of(const Scene &scene, const PoseSet &poses) {
    AssetByteAccount account;
    std::vector<const ModelAsset *> counted;
    for (std::size_t at = 0; at < scene.models.size(); at++) {
        const ModelInstance &instance = scene.models[at];
        const ModelAsset *asset = instance.asset.get();
        bool seen = false;
        for (const ModelAsset *one : counted)
            seen = seen || one == asset;
        if (!seen) {
            counted.push_back(asset);
            account.shared += asset_bytes(*asset);
            account.assets++;
        }
        //   这一份实例那些姿态字节住在会话的姿态表里，仍记在这一行上。
        account.exclusive += instance_bytes(instance);
        if (at < poses.size())
            account.exclusive += poses.at(at).bones.size() * sizeof(BonePoseSample);
    }
    return account;
}

std::vector<AssetSlotRow> asset_slot_rows(const Scene &scene) {
    std::vector<AssetSlotRow> rows;
    for (const ModelInstance &instance : scene.models) {
        AssetSlotRow *row = nullptr;
        for (AssetSlotRow &one : rows) {
            if (one.id == instance.asset->id)
                row = &one;
        }
        if (row == nullptr) {
            AssetSlotRow fresh;
            fresh.id = instance.asset->id;
            fresh.path = instance.asset->key.path;
            fresh.source_bytes = instance.asset->source_bytes.size();
            fresh.bytes = asset_bytes(*instance.asset);
            rows.push_back(fresh);
            row = &rows.back();
        }
        row->instances++;
    }
    return rows;
}

std::vector<ModelAssetRow> model_asset_rows(const Scene &scene) {
    std::vector<ModelAssetRow> rows;
    rows.reserve(scene.models.size());
    for (std::size_t index = 0; index < scene.models.size(); index++) {
        ModelAssetRow row;
        row.index = index;
        row.identity = scene.models[index].identity;
        row.asset_id = scene.models[index].asset->id;
        row.source_bytes = scene.models[index].asset->source_bytes.size();
        rows.push_back(row);
    }
    return rows;
}

} // namespace session
}
