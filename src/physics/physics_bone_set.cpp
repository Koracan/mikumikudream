#include "physics/physics_bone_set.h"

#include "core/model_asset.h"

#include <algorithm>
#include <set>

namespace mmdm {

namespace {

void add_the_ancestors(const DeformSkeleton &skeleton, BoneIndex bone, std::vector<char> *in, bool *grew) {
    for (BoneIndex walk = bone; walk >= 0;) {
        const std::size_t index = static_cast<std::size_t>(walk);
        if (index >= in->size())
            break;
        if ((*in)[index] == 0) {
            (*in)[index] = 1;
            *grew = true;
        }
        const Bone *at = skeleton.at(walk);
        walk = at == nullptr ? -1 : at->parent;
    }
}

//   The bones one morph can move: the offsets it carries itself and the bones of the morphs its groups pull in (a
//   group is a reference to another morph, so the walk keeps the ones it has already read).
void the_bones_a_morph_moves(const ModelAsset &asset, int morph, std::vector<char> *bones, std::set<int> *seen) {
    if (morph < 0 || !seen->insert(morph).second || static_cast<std::size_t>(morph) >= asset.morphs.size())
        return;
    const Morph &one = asset.morphs[static_cast<std::size_t>(morph)];
    for (const MorphBoneOffset &offset : one.bones) {
        const std::size_t bone = static_cast<std::size_t>(offset.bone);
        if (offset.bone >= 0 && bone < bones->size())
            (*bones)[bone] = 1;
    }
    for (const MorphGroupOffset &group : one.groups)
        the_bones_a_morph_moves(asset, group.morph, bones, seen);
}

std::vector<BoneIndex> the_bones_named(const DeformSkeleton &skeleton, const std::vector<std::string> &names) {
    std::vector<BoneIndex> out;
    out.reserve(names.size());
    for (const std::string &name : names)
        out.push_back(name.empty() ? -1 : skeleton.find(name));
    return out;
}

void sort_and_drop_the_repeats(std::vector<std::string> *names) {
    std::sort(names->begin(), names->end());
    names->erase(std::unique(names->begin(), names->end()), names->end());
}

}

Identity the_physics_bone_set_key(const std::vector<PhysicsModelSource> &models, const std::vector<Identity> &graphs) {
    std::vector<Identity> children;
    children.reserve(models.size() * 2);
    for (std::size_t model = 0; model < models.size(); model++) {
        const ModelAsset *asset = models[model].asset;
        CanonicalBytes bytes;
        bytes.text(asset == nullptr ? std::string() : asset->key.text());
        if (asset != nullptr) {
            const DeformSkeleton &skeleton = asset->skeleton;
            bytes.size(skeleton.bones.size());
            for (const Bone &bone : skeleton.bones) {
                bytes.i64(bone.parent);
                bytes.flag(bone.ik.enabled);
                bytes.i64(bone.ik.target);
                bytes.i64(bone.append.parent);
                bytes.f32(bone.append.ratio);
            }
            bytes.size(asset->rigid_bodies.size());
            for (const RigidBody &body : asset->rigid_bodies)
                bytes.i64(body.bone);
            bytes.size(asset->morphs.size());
            for (const Morph &morph : asset->morphs) {
                bytes.text(morph.name);
                bytes.size(morph.bones.size());
                for (const MorphBoneOffset &offset : morph.bones)
                    bytes.i64(offset.bone);
                bytes.size(morph.groups.size());
                for (const MorphGroupOffset &group : morph.groups)
                    bytes.i64(group.morph);
            }
        }
        children.push_back(merkle_identity("session.physical-bone-set.asset", nullptr, 0, bytes.value()));
        children.push_back(model < graphs.size() ? graphs[model] : Identity{});
    }
    return merkle_identity("session.physical-bone-set", children.data(), children.size(), std::string_view());
}

PhysicsBoneSet physics_bone_set_of(const std::vector<PhysicsModelSource> &models,
                                   const std::vector<PhysicsGraphSource> &graphs) {
    PhysicsBoneSet out;
    out.bones.resize(models.size());
    out.morphs.resize(models.size());
    out.controllers.resize(models.size());
    for (std::size_t model = 0; model < models.size(); model++) {
        const ModelAsset *asset = models[model].asset;
        if (asset == nullptr)
            continue;
        const DeformSkeleton &skeleton = asset->skeleton;
        std::vector<char> in(skeleton.bones.size(), 0);
        bool grew = true;
        for (const RigidBody &body : asset->rigid_bodies)
            add_the_ancestors(skeleton, body.bone, &in, &grew);
        const PhysicsGraphSource empty;
        const PhysicsGraphSource &graph = model < graphs.size() ? graphs[model] : empty;
        const std::vector<BoneIndex> writes = the_bones_named(skeleton, graph.writes);
        const std::vector<BoneIndex> reads = the_bones_named(skeleton, graph.reads);
        while (grew) {
            grew = false;
            for (std::size_t bone = 0; bone < skeleton.bones.size(); bone++) {
                if (in[bone] == 0)
                    continue;
                const Bone &at = skeleton.bones[bone];
                if (at.append.parent >= 0)
                    add_the_ancestors(skeleton, at.append.parent, &in, &grew);
            }
            bool the_chain_reaches_the_world = false;
            for (BoneIndex bone : writes) {
                if (bone >= 0 && static_cast<std::size_t>(bone) < in.size() && in[static_cast<std::size_t>(bone)] != 0)
                    the_chain_reaches_the_world = true;
            }
            if (the_chain_reaches_the_world) {
                for (BoneIndex bone : reads)
                    add_the_ancestors(skeleton, bone, &in, &grew);
            }
        }
        for (std::size_t bone = 0; bone < skeleton.bones.size(); bone++) {
            if (in[bone] != 0)
                out.bones[model].push_back(skeleton.bones[bone].name);
        }
        sort_and_drop_the_repeats(&out.bones[model]);
        for (std::size_t morph = 0; morph < asset->morphs.size(); morph++) {
            std::vector<char> moved(skeleton.bones.size(), 0);
            std::set<int> seen;
            the_bones_a_morph_moves(*asset, static_cast<int>(morph), &moved, &seen);
            bool moves_the_world = false;
            for (std::size_t bone = 0; bone < moved.size() && !moves_the_world; bone++)
                moves_the_world = moved[bone] != 0 && in[bone] != 0;
            if (moves_the_world)
                out.morphs[model].push_back(asset->morphs[morph].name);
        }
        sort_and_drop_the_repeats(&out.morphs[model]);
        out.controllers[model] = graph.controllers;
        sort_and_drop_the_repeats(&out.controllers[model]);
    }
    return out;
}

}
