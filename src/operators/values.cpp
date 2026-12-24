module;
#include "core/evaluation_model_sources.h"
#include <optional>

#include "core/editor_camera.h"
#include "physics/master_bone.h"
#include <algorithm>
#include <utility>
#include "core/project_value.h"
#include <cstddef>
#include <string>
#include <vector>
#include "core/physics_profile.h"
#include "core/physics_stepper.h"
#include "core/pose_set.h"
#include "core/display_options.h"
#include "core/viewport_site.h"
#include <array>
#include <map>
#include <memory>
#include "core/camera.h"
#include <cstdint>
#include <deque>
#include "core/physics_report.h"
#include <functional>
#include <span>
#include "core/physics_snapshot.h"
#include "core/gesture_override.h"

module mmdm.operator_values;

import mmdm.cpu_render;
import mmdm.crossings;
import mmdm.edit;
import mmdm.eval;
import mmdm.gizmo;
import mmdm.math;
import mmdm.merkle;
import mmdm.model;
import mmdm.motion;
import mmdm.operator_base;
import mmdm.persistent;
import mmdm.session;
import mmdm.text;
import mmdm.types;

namespace mmdm {
namespace operators {

ResolvedPreroll resolved_preroll(const EditData &edit) {
    const PrerollOverride &document = edit.project().preroll();
    if (document.overridden)
        return ResolvedPreroll{document.settings, PrerollSource::Document};
    return ResolvedPreroll{resolved_profile(edit).preroll, PrerollSource::Profile};
}

PhysicsPrerollSettings preroll_in_effect(const EditData &edit, const session::View &view) {
    PhysicsPrerollSettings settings = resolved_preroll(edit).settings;
    const GestureOverridePrerollCurve &draft = view.candidate().preroll_curve;
    if (draft.holds())
        settings.curve = draft.curve;
    return settings;
}

std::size_t camera_keys(const EditData &edit) { return edit.camera_keys().size(); }

FrameIndex camera_track_end(const EditData &edit) {
    const std::optional<FrameIndex> last = edit.camera_keys().last_frame();
    return last.has_value() ? *last : 0;
}

FrameIndex max_key_frame(const EditData &edit) {
    FrameIndex reach = edit.start_frame();
    for (std::size_t model = 0; model < edit.models(); model++) {
        const FrameIndex last = max_key_frame_of_model(edit, model);
        reach = last > reach ? last : reach;
    }
    const FrameIndex camera = derived_store().max_key_frame_of_camera(edit.camera_keys());
    return camera > reach ? camera : reach;
}

int display_frame(const EditData &edit, const session::View &view) {
    const FrameIndex cursor = view.cursor();
    if (cursor < 0)
        return static_cast<int>(cursor);
    const FrameIndex start = edit.start_frame();
    return static_cast<int>(cursor < start ? start : cursor);
}

session::View playback_beat(const EditData &edit, const session::View &view) {
    if (!view.playing())
        return view;
    const FrameIndex reach = max_key_frame(edit);
    const FrameIndex standing = frame_this_session_stands_on(edit, view);
    if (standing >= reach)
        return session::write_playback(view, false);
    const session::View moved = session::write_cursor(view, standing + 1);
    return standing + 1 >= reach ? session::write_playback(moved, false) : moved;
}

FrameIndex frame_this_session_stands_on(const EditData &edit, const session::View &view) {
    const int displayed = display_frame(edit, view);
    return static_cast<FrameIndex>(displayed >= 0 ? displayed : static_cast<int>(edit.start_frame()));
}

values::SceneCamera scene_camera_at(const EditData &edit, const session::View &view, FrameIndex frame) {
    if (const GestureOverrideCamera *candidate = view.candidate().camera_at();
        candidate != nullptr && candidate->camera.frame == frame)
        return values::SceneCamera{candidate->camera, values::SceneCameraSource::Candidate};
    const GestureOverrideCurve &curves = view.candidate().curve;
    return values::scene_camera_at(edit.camera_keys(), frame, curves.holds() && curves.on_camera ? &curves : nullptr);
}

values::SceneCamera camera_viewport_looks_through(const EditData &edit, const session::View &view, FrameIndex frame) {
    if (view.attached() || !view.editor_camera().active)
        return scene_camera_at(edit, view, frame);
    values::SceneCamera out;
    out.camera = editor_camera_parameters(view.editor_camera(), frame);
    out.source = values::SceneCameraSource::EditorCamera;
    return out;
}

std::size_t index_of_model(const EditData &edit, int identity) {
    for (std::size_t index = 0; index < edit.models(); index++) {
        const Model *model = edit.model_at(index);
        if (model != nullptr && model->model_identity() == identity)
            return index;
    }
    return edit.models();
}

int model_identity_at(const EditData &edit, std::size_t index) {
    const Model *model = edit.model_at(index);
    return model == nullptr ? 0 : model->model_identity();
}

std::string model_identity_cell(const EditData &edit, std::size_t index) {
    const int identity = model_identity_at(edit, index);
    return identity == 0 ? std::string() : model_identity_text(identity);
}

std::string model_reference(const EditData &edit, std::size_t index) {
    const Model *held = edit.model_at(index);
    if (held == nullptr)
        return std::string();
    return held->record().reference().empty() ? held->record().source_path() : held->record().reference();
}

std::vector<std::string> model_order(const EditData &edit) {
    std::vector<std::string> order;
    order.reserve(edit.models());
    for (std::size_t index = 0; index < edit.models(); index++)
        order.push_back(model_identity_cell(edit, index));
    return order;
}

std::vector<session::ModelRow> model_rows(const EditData &edit) {
    std::vector<session::ModelRow> rows;
    rows.reserve(edit.models());
    for (std::size_t index = 0; index < edit.models(); index++) {
        session::ModelRow row;
        row.position = static_cast<long long>(index);
        row.identity = model_identity_cell(edit, index);
        const ModelAsset *asset = asset_of(edit, index);
        row.name = asset == nullptr ? std::string() : asset->name;
        row.master_bone = asset == nullptr ? std::string() : master_bone_name_of(asset->skeleton);
        rows.push_back(std::move(row));
    }
    return rows;
}

session::CurrentModel current_model(const EditData &edit, const session::View &view) {
    const std::size_t index = index_of_model(edit, view.selection().model_identity);
    session::CurrentModel cell;
    cell.present = index < edit.models();
    cell.index = index;
    return cell;
}

session::View view_on_the_edit_data(const EditData &edit, const session::View &view) {
    if (index_of_model(edit, view.selection().model_identity) < edit.models())
        return view;
    if (edit.models() == 0)
        return view.selection().model_identity == 0 ? view : session::write_selection(view, session::Selection{});
    return session::write_selection(view, session::selection_on_model(view.selection(), model_identity_at(edit, 0)));
}

namespace {

std::string identities_of(const std::vector<std::string> &order) {
    if (order.empty())
        return "(none)";
    TextBuilder out;
    write_joined(out, order, ",");
    return out.take();
}

}

bool model_identity_in_text(std::string_view text, int *identity) {
    if (identity == nullptr || text.size() < 2 || text[0] != '#')
        return false;
    long long value = 0;
    for (std::size_t at = 1; at < text.size(); at++) {
        const char digit = text[at];
        if (digit < '0' || digit > '9')
            return false;
        value = value * 10 + (digit - '0');
        if (value > 1000000000LL)
            return false;
    }
    if (value <= 0)
        return false;
    *identity = static_cast<int>(value);
    return true;
}

std::string not_a_model_identity(const EditData &edit, std::string_view text) {
    const std::vector<std::string> order = model_order(edit);
    return TextBuilder()
        .literal("'")
        .literal(text)
        .literal("' is not a model identity: a model is named the way the readings write it down"
                 " (#3), and a position is not an identity (this scene holds ")
        .integer(static_cast<long long>(order.size()))
        .literal(" model instance(s): ")
        .literal(identities_of(order))
        .literal(")")
        .take();
}

bool model_a_call_names(const EditData &edit, const session::View &view, bool named, std::string_view text,
                        std::size_t *index, std::string *refusal) {
    if (index == nullptr || refusal == nullptr)
        return false;
    refusal->clear();
    //   The identities of the whole scene are the words of a refusal and the list a name is matched against; a call that
    //   names no model and stands on a current one never reads them.
    if (!named) {
        const session::CurrentModel standing = current_model(edit, view);
        if (standing.present) {
            *index = standing.index;
            return true;
        }
        const std::vector<std::string> order = model_order(edit);
        *refusal = TextBuilder()
                       .literal("nobody named a model and this scene has no current model (it holds ")
                       .integer(static_cast<long long>(order.size()))
                       .literal(" model instance(s): ")
                       .literal(identities_of(order))
                       .literal(")")
                       .take();
        return false;
    }
    for (std::size_t at = 0; at < edit.models(); at++) {
        if (model_identity_cell(edit, at) == text) {
            *index = at;
            return true;
        }
    }
    const std::vector<std::string> order = model_order(edit);
    int identity = 0;
    if (!model_identity_in_text(text, &identity)) {
        *refusal = not_a_model_identity(edit, text);
        return false;
    }
    *refusal = TextBuilder()
                   .literal("no model of this scene carries the identity ")
                   .literal(text)
                   .literal(" (the scene holds ")
                   .integer(static_cast<long long>(order.size()))
                   .literal(" model instance(s): ")
                   .literal(identities_of(order))
                   .literal(")")
                   .take();
    return false;
}

std::string model_cell(const EditData &edit, const ModelAsset *asset, std::size_t index) {
    if (asset == nullptr)
        return std::string("no model");
    TextBuilder text;
    text.literal("model ")
        .integer(static_cast<long long>(index))
        .literal(" (identity ")
        .literal(model_identity_cell(edit, index))
        .literal(", name ");
    if (asset->name.empty())
        text.literal("(unnamed)");
    else
        text.literal("'").literal(asset->name).literal("'");
    return text.literal(")").take();
}

std::string main_bone_name(const session::View &view, const ModelAsset *standing) {
    const session::Selection &selection = view.selection();
    if (standing == nullptr || selection.bones.empty())
        return std::string();
    const BoneIndex bone = selection.main_bone();
    if (bone < 0 || static_cast<std::size_t>(bone) >= standing->skeleton.bones.size())
        return std::string();
    return standing->skeleton.bones[static_cast<std::size_t>(bone)].name;
}

std::vector<std::string> selected_bone_names(const session::View &view, const ModelAsset *standing) {
    std::vector<std::string> names;
    if (standing == nullptr)
        return names;
    const Skeleton &skeleton = standing->skeleton;
    view.selection().bones.for_each([&](const BoneIndex bone) {
        if (static_cast<std::size_t>(bone) < skeleton.bones.size())
            names.push_back(skeleton.bones[static_cast<std::size_t>(bone)].name);
    });
    return names;
}

std::vector<int> selected_morph_indices(const session::View &view, const ModelAsset *standing) {
    std::vector<int> indices;
    if (standing == nullptr)
        return indices;
    view.selection().morphs.for_each([&](const std::string &name) {
        for (std::size_t index = 0; index < standing->morphs.size(); ++index) {
            if (standing->morphs[index].name != name)
                continue;
            indices.push_back(static_cast<int>(index));
            break;
        }
    });
    return indices;
}

std::vector<std::string> morph_names_of(const std::vector<int> &indices, const ModelAsset *standing) {
    std::vector<std::string> names;
    if (standing == nullptr)
        return names;
    for (const int index : indices)
        names.push_back(standing->morphs[static_cast<std::size_t>(index)].name);
    return names;
}

std::vector<std::string> candidate_bone_names(const session::View &view, const ModelAsset *standing) {
    std::vector<std::string> names;
    if (standing == nullptr)
        return names;
    const GestureOverride &candidate = view.candidate();
    const Skeleton &skeleton = standing->skeleton;
    const int standing_identity = view.selection().model_identity;
    for (const GestureOverrideBone &entry : candidate.bones) {
        if (!candidate.belongs_to(standing_identity) || !entry.holds() ||
            static_cast<std::size_t>(entry.bone) >= skeleton.bones.size())
            continue;
        names.push_back(skeleton.bones[static_cast<std::size_t>(entry.bone)].name);
    }
    return names;
}

std::vector<std::string> candidate_morph_names(const session::View &view) {
    std::vector<std::string> names;
    const GestureOverride &candidate = view.candidate();
    if (!candidate.belongs_to(view.selection().model_identity))
        return names;
    for (const GestureOverrideMorph &entry : candidate.morphs) {
        if (entry.holds())
            names.push_back(entry.name);
    }
    return names;
}

const IkChain *chain_of_the_switch_cell(const session::View &view, const ModelAsset &asset, const IkChainList &chains) {
    const BoneIndex bone = view.selection().main_bone();
    const bool a_bone_stands = bone >= 0 && static_cast<std::size_t>(bone) < asset.skeleton.bones.size();
    const std::string name =
        a_bone_stands ? asset.skeleton.bones[static_cast<std::size_t>(bone)].name : view.selection().controller;
    bool a_pole = false;
    const IkChain *chain = chain_naming_controller(chains, name, &a_pole);
    return chain != nullptr && !a_pole ? chain : nullptr;
}

}
}
