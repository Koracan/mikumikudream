#include "eval/crossings_compose.h"

#include "core/bone_hierarchy.h"
#include "eval/append_source.h"

#include <algorithm>
#include <numeric>
#include <utility>

namespace mmdm {

namespace {

void parent_first_order_of(const std::vector<BoneIndex> &parents, std::vector<BoneIndex> *out) {
    const std::size_t count = parents.size();
    std::vector<std::vector<BoneIndex>> kids(count);
    std::vector<BoneIndex> pending;
    for (std::size_t i = 0; i < count; i++) {
        const BoneIndex parent = parents[i];
        if (parent >= 0 && static_cast<std::size_t>(parent) < count)
            kids[static_cast<std::size_t>(parent)].push_back(static_cast<BoneIndex>(i));
        else
            pending.push_back(static_cast<BoneIndex>(i));
    }
    out->clear();
    out->reserve(count);
    std::vector<BoneIndex> stack(pending.rbegin(), pending.rend());
    while (!stack.empty()) {
        const BoneIndex bone = stack.back();
        stack.pop_back();
        out->push_back(bone);
        const std::vector<BoneIndex> &children = kids[static_cast<std::size_t>(bone)];
        for (std::size_t at = children.size(); at-- > 0;)
            stack.push_back(children[at]);
    }
}

//   The order a frame's two passes walk the bones in: by deform layer, and by bone index inside one layer.
void deform_order_of(const DeformSkeleton &skeleton, std::vector<BoneIndex> *out) {
    out->resize(skeleton.bones.size());
    std::iota(out->begin(), out->end(), BoneIndex{0});
    std::stable_sort(out->begin(), out->end(), [&skeleton](BoneIndex a, BoneIndex b) {
        return skeleton.bones[static_cast<std::size_t>(a)].deform_layer <
               skeleton.bones[static_cast<std::size_t>(b)].deform_layer;
    });
}

char flag_at(const std::vector<char> &flags, std::size_t at) { return at < flags.size() ? flags[at] : 0; }

}

ComposedReverse the_reverse_dependencies_of(const DeformSkeleton &skeleton,
                                            std::span<const WorldWrittenRow> written_back, std::size_t model,
                                            std::span<const int> hanging_of_bone) {
    const std::size_t count = skeleton.bones.size();
    ComposedReverse out;
    out.appends.assign(count, 0);
    out.driven.assign(count, 0);
    out.written_back.assign(count, 0);
    out.hangs.assign(count, 0);
    for (std::size_t i = 0; i < count; i++)
        out.appends[i] = eats_append(skeleton, i) ? 1 : 0;
    for (std::size_t i = 0; i < count; i++) {
        const BoneIk &ik = skeleton.bones[i].ik;
        if (!ik.enabled)
            continue;
        ComposedIkBlock block;
        block.goal = static_cast<BoneIndex>(i);
        block.target = ik.target;
        for (const IkJointLimit &limit : ik.joint_limits) {
            if (limit.bone < 0 || static_cast<std::size_t>(limit.bone) >= count)
                continue;
            out.driven[static_cast<std::size_t>(limit.bone)] = 1;
            block.links.push_back(limit.bone);
        }
        if (block.links.empty() || block.target < 0 || static_cast<std::size_t>(block.target) >= count)
            continue;
        out.ik_blocks.push_back(std::move(block));
    }
    for (const WorldWrittenRow &row : written_back) {
        if (row.model == model && row.bone < count)
            out.written_back[row.bone] = 1;
    }
    for (std::size_t i = 0; i < count && i < hanging_of_bone.size(); i++)
        out.hangs[i] = hanging_of_bone[i] >= 0 ? 1 : 0;
    return out;
}

void compose_the_candidate_pose(const DeformSkeleton &skeleton, std::span<const BonePose> settled,
                                std::span<const ComposedTurn> turns, const ComposedReverse &reverse,
                                ComposedWorlds *out) {
    out->world.clear();
    out->from_the_door = 0;
    out->moved.clear();
    const std::size_t count = skeleton.bones.size();
    if (settled.size() != count) {
        out->from_the_door = count;
        return;
    }
    std::vector<BoneIndex> parents(count, -1);
    for (std::size_t i = 0; i < count; i++)
        parents[i] = bone_link(skeleton, static_cast<BoneIndex>(i)).parent;
    std::vector<BoneIndex> first;
    parent_first_order_of(parents, &first);
    std::vector<BoneIndex> deform;
    deform_order_of(skeleton, &deform);

    std::vector<char> turned(count, 0);
    std::vector<Quat> turn_of(count);
    for (const ComposedTurn &turn : turns) {
        if (turn.bone < 0 || static_cast<std::size_t>(turn.bone) >= count)
            continue;
        turned[static_cast<std::size_t>(turn.bone)] = 1;
        turn_of[static_cast<std::size_t>(turn.bone)] = turn.rotation;
    }

    std::vector<char> appends(count, 0);
    std::vector<BoneIndex> source_of(count, -1);
    for (std::size_t i = 0; i < count; i++) {
        appends[i] = flag_at(reverse.appends, i);
        if (appends[i] != 0)
            source_of[i] = skeleton.bones[i].append.parent;
    }

    //   Which numbers a turn moves by itself, which worlds follow, and which IK solves answer differently than they did:
    //   every one of the three grows the others, so they settle together.
    std::vector<char> append_changed(count, 0);
    std::vector<char> shifted_by_ik(count, 0);
    std::vector<char> numbers(count, 0);
    std::vector<char> moved(count, 0);
    for (std::size_t round = 0; round <= count; round++) {
        bool flipped = false;
        for (std::size_t i = 0; i < count; i++) {
            const char was = numbers[i];
            numbers[i] = (turned[i] != 0 || append_changed[i] != 0 || shifted_by_ik[i] != 0) ? 1 : 0;
            flipped = flipped || numbers[i] != was;
        }
        for (const BoneIndex bone : first) {
            const std::size_t i = static_cast<std::size_t>(bone);
            const BoneIndex parent = parents[i];
            const char was = moved[i];
            moved[i] = (numbers[i] != 0 || (parent >= 0 && moved[static_cast<std::size_t>(parent)] != 0)) ? 1 : 0;
            flipped = flipped || moved[i] != was;
        }
        for (const ComposedIkBlock &block : reverse.ik_blocks) {
            bool reads_a_moved_bone = block.goal >= 0 && moved[static_cast<std::size_t>(block.goal)] != 0;
            reads_a_moved_bone =
                reads_a_moved_bone || (block.target >= 0 && moved[static_cast<std::size_t>(block.target)] != 0);
            for (const BoneIndex link : block.links) {
                if (moved[static_cast<std::size_t>(link)] != 0)
                    reads_a_moved_bone = true;
            }
            if (!reads_a_moved_bone)
                continue;
            for (const BoneIndex link : block.links) {
                if (shifted_by_ik[static_cast<std::size_t>(link)] == 0) {
                    shifted_by_ik[static_cast<std::size_t>(link)] = 1;
                    flipped = true;
                }
            }
        }
        for (std::size_t i = 0; i < count; i++) {
            if (appends[i] == 0 || append_changed[i] != 0)
                continue;
            const BoneIndex source = source_of[i];
            if (source < 0 || static_cast<std::size_t>(source) >= count)
                continue;
            if (numbers[static_cast<std::size_t>(source)] != 0) {
                append_changed[i] = 1;
                flipped = true;
            }
        }
        if (!flipped)
            break;
    }
    out->moved = moved;

    //   Which bones this layer cannot answer for: the ones an IK solve answers by reading bones that moved, the ones a
    //   write-back placed, the ones that hang on another model, whatever appends one of those, and every bone below one.
    std::vector<char> unknown_numbers(count, 0);
    std::vector<char> door(count, 0);
    for (std::size_t round = 0; round <= count; round++) {
        bool flipped = false;
        for (std::size_t i = 0; i < count; i++) {
            char value = shifted_by_ik[i];
            const BoneIndex source = source_of[i];
            if (value == 0 && appends[i] != 0 && source >= 0 && static_cast<std::size_t>(source) < count)
                value = unknown_numbers[static_cast<std::size_t>(source)];
            if (value != unknown_numbers[i]) {
                unknown_numbers[i] = value;
                flipped = true;
            }
        }
        for (const BoneIndex bone : first) {
            const std::size_t i = static_cast<std::size_t>(bone);
            const BoneIndex parent = parents[i];
            const char value = (unknown_numbers[i] != 0 || (flag_at(reverse.written_back, i) != 0 && moved[i] != 0) ||
                                (flag_at(reverse.hangs, i) != 0 && moved[i] != 0) ||
                                (parent >= 0 && door[static_cast<std::size_t>(parent)] != 0))
                                   ? 1
                                   : 0;
            if (value != door[i]) {
                door[i] = value;
                flipped = true;
            }
        }
        if (!flipped)
            break;
    }
    for (std::size_t i = 0; i < count; i++)
        out->from_the_door += door[i] != 0 ? 1 : 0;
    if (out->from_the_door != 0)
        return;

    //   The numbers an append reads are the ones its source carries at the moment the pass reaches it, which is not always
    //   the settled one: a source the pass has not reached yet carries no append at all, and a link carries the solve's
    //   rotation only once its block's turn has come. The two passes are walked as the evaluator walks them for that.
    std::vector<Vec3> initial_translate(count);
    for (std::size_t i = 0; i < count; i++)
        initial_translate[i] = bone_rest_offset(skeleton, static_cast<BoneIndex>(i));
    std::vector<Vec3> append_translate(count);
    std::vector<Quat> append_rotate(count);
    std::vector<Quat> ik_rotate(count);
    const auto recompute_append = [&](std::size_t i) {
        const std::size_t source = static_cast<std::size_t>(source_of[i]);
        AppendSourcePose from;
        from.anim_translate = settled[source].anim_translate;
        from.anim_rotate = turned[source] != 0 ? turn_of[source] : settled[source].anim_rotate;
        from.base_translate = settled[source].base_translate;
        from.base_rotate = settled[source].base_rotate;
        from.initial_translate = initial_translate[source];
        from.append_translate = append_translate[source];
        from.append_rotate = append_rotate[source];
        from.ik_rotate = ik_rotate[source];
        from.parent_has_append = appends[source] != 0;
        from.parent_is_ik_link = flag_at(reverse.driven, source) != 0;
        const BoneAppend &append = skeleton.bones[i].append;
        append_translate[i] = append_translate_from(from, append);
        append_rotate[i] = append_rotate_from(from, append);
    };
    for (const BoneIndex bone : deform) {
        const std::size_t i = static_cast<std::size_t>(bone);
        if (appends[i] != 0) {
            if (append_changed[i] != 0) {
                recompute_append(i);
            } else {
                append_translate[i] = settled[i].append_translate;
                append_rotate[i] = settled[i].append_rotate;
            }
        }
        if (!skeleton.bones[i].ik.enabled)
            continue;
        for (const ComposedIkBlock &block : reverse.ik_blocks) {
            if (block.goal != bone)
                continue;
            for (const BoneIndex link : block.links)
                ik_rotate[static_cast<std::size_t>(link)] = settled[static_cast<std::size_t>(link)].ik_rotate;
        }
    }
    for (const BoneIndex bone : deform) {
        const std::size_t i = static_cast<std::size_t>(bone);
        if (!skeleton.bones[i].deform_after_physics || appends[i] == 0 || append_changed[i] == 0)
            continue;
        recompute_append(i);
    }

    out->world.resize(count);
    for (const BoneIndex bone : first) {
        const std::size_t i = static_cast<std::size_t>(bone);
        const BoneIndex parent = parents[i];
        if (moved[i] == 0) {
            out->world[i] = settled[i].world;
            continue;
        }
        Vec3 translate = settled[i].translate;
        if (append_changed[i] != 0)
            translate = (settled[i].base_translate + settled[i].anim_translate) + append_translate[i];
        const Quat anim = turned[i] != 0 ? turn_of[i] : settled[i].anim_rotate;
        Quat rotate = quat_mul(anim, settled[i].base_rotate);
        rotate = quat_mul(settled[i].ik_rotate, rotate);
        rotate = quat_mul(rotate, append_changed[i] != 0 ? append_rotate[i] : settled[i].append_rotate);
        const Mat4 local = mat4_from_trs(translate, quat_normalize(rotate));
        out->world[i] = mat4_mul(parent >= 0 ? out->world[static_cast<std::size_t>(parent)] : Mat4{}, local);
    }
}

}
