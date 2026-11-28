#include "physics/physics_bone_set.h"

#include "core/edit_values.h"
#include "core/external_parent.h"
#include "core/model_asset.h"
#include "physics/master_bone.h"

#include <algorithm>
#include <cstddef>
#include <set>
#include <string>
#include <vector>

namespace mmdm {

namespace {

constexpr std::size_t kNoModel = static_cast<std::size_t>(-1);

void add_ancestors(const DeformSkeleton &skeleton, BoneIndex bone, std::vector<char> *in, bool *grew) {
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
void bones_a_morph_moves(const ModelAsset &asset, int morph, std::vector<char> *bones, std::set<int> *seen) {
    if (morph < 0 || !seen->insert(morph).second || static_cast<std::size_t>(morph) >= asset.morphs.size())
        return;
    const Morph &one = asset.morphs[static_cast<std::size_t>(morph)];
    for (const MorphBoneOffset &offset : one.bones) {
        const std::size_t bone = static_cast<std::size_t>(offset.bone);
        if (offset.bone >= 0 && bone < bones->size())
            (*bones)[bone] = 1;
    }
    for (const MorphGroupOffset &group : one.groups)
        bones_a_morph_moves(asset, group.morph, bones, seen);
}

std::vector<BoneIndex> bones_named(const DeformSkeleton &skeleton, const std::vector<std::string> &names) {
    std::vector<BoneIndex> out;
    out.reserve(names.size());
    for (const std::string &name : names)
        out.push_back(name.empty() ? -1 : skeleton.find(name));
    return out;
}

void sort_and_drop_repeats(std::vector<std::string> *names) {
    std::sort(names->begin(), names->end());
    names->erase(std::unique(names->begin(), names->end()), names->end());
}

//   What one model's own graph can reach into its skeleton, and the chains that decide it: the reach grows here and the
//   cross-model walk below adds to it, so the two share one accumulator instead of one set each.
struct Reach {
    std::vector<char> in;
    std::vector<BoneIndex> writes;
    std::vector<BoneIndex> reads;
};

//   The bones one model's graph reads: the ancestors of the bones its bodies sit on, the append parents of what it
//   reaches, and - once a chain of it can move a bone the world reaches - the bones that chain reads. A graph arrives as
//   names, so this is the one place a name becomes a bone.
void close_the_graph(const ModelAsset &asset, Reach *reach) {
    const DeformSkeleton &skeleton = asset.skeleton;
    bool grew = true;
    while (grew) {
        grew = false;
        for (std::size_t bone = 0; bone < skeleton.bones.size(); bone++) {
            if (reach->in[bone] == 0)
                continue;
            const Bone &at = skeleton.bones[bone];
            if (at.append.parent >= 0)
                add_ancestors(skeleton, at.append.parent, &reach->in, &grew);
        }
        bool chain_reaches_world = false;
        for (BoneIndex bone : reach->writes) {
            if (bone >= 0 && static_cast<std::size_t>(bone) < reach->in.size() &&
                reach->in[static_cast<std::size_t>(bone)] != 0)
                chain_reaches_world = true;
        }
        if (chain_reaches_world) {
            for (BoneIndex bone : reach->reads)
                add_ancestors(skeleton, bone, &reach->in, &grew);
        }
    }
}

const PhysicsGraphSource &the_graph_of(const std::vector<PhysicsGraphSource> &graphs, std::size_t model) {
    static const PhysicsGraphSource none;
    return model < graphs.size() ? graphs[model] : none;
}

//   One scene's reach written as names: one row per model, the bones in skeleton order and sorted, the morphs that move
//   one of them, and the controllers its chains name.
PhysicsBoneSet the_names_of(const std::vector<PhysicsModelSource> &models,
                            const std::vector<PhysicsGraphSource> &graphs, const std::vector<Reach> &reach) {
    PhysicsBoneSet out;
    out.bones.resize(models.size());
    out.morphs.resize(models.size());
    out.controllers.resize(models.size());
    for (std::size_t model = 0; model < models.size(); model++) {
        const ModelAsset *asset = models[model].asset;
        if (asset == nullptr)
            continue;
        const DeformSkeleton &skeleton = asset->skeleton;
        for (std::size_t bone = 0; bone < skeleton.bones.size(); bone++) {
            if (reach[model].in[bone] != 0)
                out.bones[model].push_back(skeleton.bones[bone].name);
        }
        sort_and_drop_repeats(&out.bones[model]);
        for (std::size_t morph = 0; morph < asset->morphs.size(); morph++) {
            std::vector<char> moved(skeleton.bones.size(), 0);
            std::set<int> seen;
            bones_a_morph_moves(*asset, static_cast<int>(morph), &moved, &seen);
            bool moves_world = false;
            for (std::size_t bone = 0; bone < moved.size() && !moves_world; bone++)
                moves_world = moved[bone] != 0 && reach[model].in[bone] != 0;
            if (moves_world)
                out.morphs[model].push_back(asset->morphs[morph].name);
        }
        sort_and_drop_repeats(&out.morphs[model]);
        out.controllers[model] = the_graph_of(graphs, model).controllers;
        sort_and_drop_repeats(&out.controllers[model]);
    }
    return out;
}

//   The model one number names, or the last index (no model) when this table carries none: a record whose target is gone
//   reads as one that names no target, exactly as the plan reads it.
std::size_t the_model_numbered(const std::vector<int> &numbers, int number) {
    for (std::size_t model = 0; model < numbers.size(); model++) {
        if (numbers[model] == number)
            return model;
    }
    return kNoModel;
}

//   The other side of every binding the set can reach: a node that hangs on a bone of another model makes that bone one
//   whose pose the world reads, so it and its ancestors join the row of the model that carries it - and a bone added
//   there can hang on a third model itself, which is why this runs until it adds nothing. A record that names no target,
//   a target no model in this table answers by, and a bone no target skeleton names are dropped: a binding that cannot
//   be placed is not a place to put a world, and a ring of them simply stops adding.
bool grow_through_the_bindings(const std::vector<PhysicsModelSource> &models, const PhysicsBoneSet &set,
                               const std::vector<int> &model_numbers, std::vector<Reach> *reach) {
    bool grew = false;
    for (std::size_t model = 0; model < models.size(); model++) {
        const MotionValue *motion = models[model].motion;
        if (motion == nullptr)
            continue;
        motion->external_parent_tracks().for_each([&](const ExternalParentTrackValue &track) {
            if (!set.reaches(model, track.node_name))
                return;
            track.keyframes.for_each([&](const ExternalParentKeyframe &record) {
                if (!record.has_a_target())
                    return;
                const std::size_t target = the_model_numbered(model_numbers, record.target_model);
                if (target == kNoModel || target == model || target >= models.size())
                    return;
                const ModelAsset *asset = models[target].asset;
                if (asset == nullptr)
                    return;
                const BoneIndex bone = asset->skeleton.find(record.target_bone);
                if (bone < 0)
                    return;
                add_ancestors(asset->skeleton, bone, &(*reach)[target].in, &grew);
            });
        });
    }
    return grew;
}

}

bool PhysicsBoneSet::reaches(std::size_t model, const std::string &node) const {
    const auto holds = [&node](const std::vector<std::string> &names) {
        return std::binary_search(names.begin(), names.end(), node);
    };
    return (model < bones.size() && holds(bones[model])) || (model < controllers.size() && holds(controllers[model]));
}

PhysicsBoneSet physics_bone_set_of(const std::vector<PhysicsModelSource> &models,
                                   const std::vector<PhysicsGraphSource> &graphs,
                                   const std::vector<int> &model_numbers) {
    std::vector<Reach> reach(models.size());
    for (std::size_t model = 0; model < models.size(); model++) {
        const ModelAsset *asset = models[model].asset;
        if (asset == nullptr)
            continue;
        reach[model].in.assign(asset->skeleton.bones.size(), 0);
        bool grew = true;
        for (const RigidBody &body : asset->rigid_bodies)
            add_ancestors(asset->skeleton, body.bone, &reach[model].in, &grew);
        //   The bone a standing start moves is a bone the world reads, even when no body sits on it: a key on it that the
        //   world cannot reach leaves the world standing on the last stance it computed.
        add_ancestors(asset->skeleton, master_bone_of(asset->skeleton), &reach[model].in, &grew);
        reach[model].writes = bones_named(asset->skeleton, the_graph_of(graphs, model).writes);
        reach[model].reads = bones_named(asset->skeleton, the_graph_of(graphs, model).reads);
        close_the_graph(*asset, &reach[model]);
    }
    //   An edge is read off the names, so the set is written once before the walk can ask which of its nodes hang, and
    //   the graph of every model is closed again over a bone the walk added: that bone's append parent and the chains
    //   that read it are bones the world reads too.
    PhysicsBoneSet out = the_names_of(models, graphs, reach);
    while (grow_through_the_bindings(models, out, model_numbers, &reach)) {
        for (std::size_t model = 0; model < models.size(); model++) {
            const ModelAsset *asset = models[model].asset;
            if (asset != nullptr)
                close_the_graph(*asset, &reach[model]);
        }
        out = the_names_of(models, graphs, reach);
    }
    return out;
}

}
