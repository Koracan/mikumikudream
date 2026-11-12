#include "operators_next/rig_family.h"

#include "core/editor_camera.h"
#include "core/log_line.h"
#include "eval/ik_apply.h"
#include "eval/ik_constraint_graph.h"
#include "eval/ik_derive.h"
#include "eval/motion_edit.h"
#include "io/json_writer.h"
#include "operators_next/derived_store.h"
#include "operators_next/operator.h"
#include "operators_next/registry.h"
#include "operators_next/the_answer.h"
#include "operators_next/the_reading_text.h"
#include "operators_next/the_values.h"
#include "report/digest.h"
#include "session/model_assets.h"
#include "session/model_usage_cells.h"
#include "session/scene_camera.h"
#include "session/selection.h"

#include <cstddef>
#include <filesystem>
#include <fstream>
#include <string>
#include <system_error>
#include <utility>
#include <vector>

namespace mmdm {
namespace operators {

namespace {

//   The frame this session stands on: the cursor pulled into the timeline's own range, or the start frame when there is
//   no frame to stand on at all.
FrameIndex the_frame_this_session_stands_on(const EditData &edit, const session::View &view) {
    const int displayed = the_display_frame(edit, view);
    return static_cast<FrameIndex>(displayed >= 0 ? displayed : static_cast<int>(edit.start_frame()));
}

//   The frame the gesture stands on: its own cell when it landed on one, the frame the document recorded otherwise. A
//   gesture nobody landed is the session's own frame, which is why this reads the view and not a counter.
FrameIndex the_frame_the_gesture_stands_on(const EditData &edit, const session::View &view) {
    if (view.gesture().frame >= 0)
        return static_cast<FrameIndex>(view.gesture().frame);
    const int recorded = edit.project().viewport().frame;
    if (recorded >= 0)
        return static_cast<FrameIndex>(recorded);
    return the_frame_this_session_stands_on(edit, view);
}

//   The scene camera's framing at one frame, with the candidate a gesture holds laid over the track: one answer for the
//   assembly, the picking and the gizmo, so the candidate and the keys cannot part company here.
session::SceneCamera the_scene_camera_at(const EditData &edit, const session::View &view, FrameIndex frame) {
    if (const GestureOverrideCamera *candidate = view.candidate().camera_at();
        candidate != nullptr && candidate->camera.frame == frame)
        return session::SceneCamera{candidate->camera, false, "candidate"};
    return session::scene_camera_at(edit.camera_keys(), edit.camera_source(), frame);
}

//   The camera this viewport looks through: the scene camera while the view is attached to it or while the editor camera
//   is not the one in use, the editor camera otherwise.
session::SceneCamera the_camera_the_viewport_looks_through(const EditData &edit, const session::View &view,
                                                           FrameIndex frame) {
    if (view.attached() || !view.editor_camera().active)
        return the_scene_camera_at(edit, view, frame);
    session::SceneCamera out;
    out.camera = editor_camera_parameters(view.editor_camera(), frame);
    out.from_track = false;
    out.source = "editor-camera";
    return out;
}

//   The machine and the pose it holds for this frame: asking for the pose is what computes it, and the key on that cell
//   is what makes a second ask free.
const SkeletonEvaluator &the_machine_of(const EditData &edit, const session::View &view, FrameIndex frame) {
    DerivedStore &derived = the_derived_store();
    derived.the_pose_at(edit, view, frame);
    return *derived.the_rig_machine();
}

bool the_pose_answers_this_frame(const EditData &edit, const session::View &view, FrameIndex frame) {
    return the_derived_store().the_pose_stands_at(edit.identity(), view.frame_key(), frame);
}

//   The two permission bits this bone carries, read where the gesture reads them: one judgement, so the panel and the
//   g / r gesture can never disagree about what a bone may do.
void name_the_cells_this_bone_can_hold(const ModelAsset &asset, int bone, PoseReading *pose) {
    if (bone < 0 || static_cast<std::size_t>(bone) >= asset.skeleton.bones.size())
        return;
    const Bone &one = asset.skeleton.bones[static_cast<std::size_t>(bone)];
    pose->can_translate = session::the_gesture_applies_to(one, false);
    pose->can_rotate = session::the_gesture_applies_to(one, true);
}

Vec3 the_world_position(const Mat4 &matrix) { return Vec3{matrix.m[3], matrix.m[7], matrix.m[11]}; }

//   One bone's seven cells: the translation and the rotation its keys carry, read in key space, which is the space the
//   panel writes them back in.
PoseReading the_pose_of_one_bone(const EditData &edit, const session::View &view, FrameIndex frame,
                             bool the_frame_has_to_be_computed) {
    PoseReading pose;
    pose.frame = static_cast<int>(frame);
    pose.bone = view.selection().main_bone();
    if (edit.models() == 0) {
        pose.problem = "this scene holds no model - a pose is one model's bone at this frame, so there is no bone to"
                       " read here (import a PMX, or open a project that carries one)";
        return pose;
    }
    const std::size_t model = the_current_model(edit, view).index;
    const ModelAsset *asset = model < edit.models() ? the_asset_of(edit, model) : nullptr;
    if (asset == nullptr) {
        pose.problem = "the model this session stands on names no file this session parsed, so there is no skeleton"
                       " this frame's pose could be read off";
        return pose;
    }
    name_the_cells_this_bone_can_hold(*asset, pose.bone, &pose);
    if (pose.bone < 0) {
        pose.problem = "no bone selected (click a bone in the viewport, or a bone row in the structure view; the model"
                       " row is the MODEL)";
        return pose;
    }
    if (!the_frame_has_to_be_computed && !the_pose_answers_this_frame(edit, view, frame)) {
        pose.problem = "this frame has not been computed yet (the picture is assembled for it later; the fields show"
                       " the last computed frame until then)";
        return pose;
    }
    const std::vector<ModelEvaluation> &rows = the_machine_of(edit, view, frame).poses_before_write_back();
    if (model >= rows.size() || static_cast<std::size_t>(pose.bone) >= rows[model].bones.size()) {
        pose.problem = "this frame's evaluation carries no bone " + std::to_string(pose.bone);
        return pose;
    }
    const BonePose &one = rows[model].bones[static_cast<std::size_t>(pose.bone)];
    pose.tx = one.anim_translate.x;
    pose.ty = one.anim_translate.y;
    pose.tz = one.anim_translate.z;
    pose.rx = one.anim_rotate.x;
    pose.ry = one.anim_rotate.y;
    pose.rz = one.anim_rotate.z;
    pose.rw = one.anim_rotate.w;
    pose.bone_name = asset->skeleton.bones[static_cast<std::size_t>(pose.bone)].name;
    pose.ok = true;
    return pose;
}

//   The weight of the selected morph at this frame: the number the picture reads, so it is the evaluation of that frame
//   that answers it and never a second sampling of the motion.
MorphWeightReading the_morph_weight_of(const EditData &edit, const session::View &view, FrameIndex frame) {
    MorphWeightReading out;
    out.frame = static_cast<int>(frame);
    if (edit.models() == 0) {
        out.problem = "this scene holds no model - a morph weight is one model's morph at this frame, so there is no"
                      " weight to read here (import a PMX, or open a project that carries one)";
        return out;
    }
    const std::size_t model = the_current_model(edit, view).index;
    const ModelAsset *asset = model < edit.models() ? the_asset_of(edit, model) : nullptr;
    const std::vector<int> selected = the_selected_morph_indices(view, asset);
    if (selected.empty()) {
        out.problem = "no morph selected (click a morph row in the structure view)";
        return out;
    }
    out.selected = true;
    out.index = selected.back();
    if (asset == nullptr || static_cast<std::size_t>(out.index) >= asset->morphs.size()) {
        out.problem = "the morph #" + std::to_string(out.index) + " is not one this model carries";
        return out;
    }
    out.morph = asset->morphs[static_cast<std::size_t>(out.index)].name;
    if (!the_pose_answers_this_frame(edit, view, frame)) {
        out.problem = "this frame has not been computed yet (the weight this panel shows is the number the picture"
                      " reads, so it comes from the evaluation of that frame)";
        return out;
    }
    const std::vector<ModelEvaluation> &rows = the_machine_of(edit, view, frame).results();
    if (model >= rows.size() || static_cast<std::size_t>(out.index) >= rows[model].morph_weights.size()) {
        out.problem = "the evaluated pose of frame " + std::to_string(frame) + " carries no weight for morph #" +
                      std::to_string(out.index);
        return out;
    }
    out.ok = true;
    out.weight = rows[model].morph_weights[static_cast<std::size_t>(out.index)];
    return out;
}

CameraFramingReading the_camera_framing_of(const EditData &edit, const session::View &view, FrameIndex frame) {
    CameraFramingReading out;
    out.selected = view.selection().on_the_scene_camera;
    out.frame = static_cast<int>(frame);
    const session::SceneCamera scene = the_scene_camera_at(edit, view, frame);
    out.source = scene.source;
    out.look_at = scene.camera.look_at;
    out.angle = scene.camera.angle;
    out.distance = scene.camera.distance;
    out.fov_degrees = scene.camera.fov_degrees;
    out.perspective = scene.camera.perspective;
    return out;
}

//   Which families are drawn: one only when at least one selected bone can carry it. A controller is not a bone and
//   holds neither bit, so a selected controller draws both.
session::GizmoHandleFamilyReading the_families_to_draw(const EditData &edit, const session::View &view) {
    session::GizmoHandleFamilyReading reading;
    const std::size_t model = the_current_model(edit, view).index;
    const ModelAsset *asset = model < edit.models() ? the_asset_of(edit, model) : nullptr;
    if (asset != nullptr) {
        const DeformSkeleton &skeleton = asset->skeleton;
        for (const BoneIndex bone : view.selection().bones) {
            if (bone < 0 || static_cast<std::size_t>(bone) >= skeleton.bones.size())
                continue;
            const Bone &one = skeleton.bones[static_cast<std::size_t>(bone)];
            reading.selected += 1;
            reading.can_translate += session::the_bone_can_be_translated(one) ? 1 : 0;
            reading.can_rotate += session::the_bone_can_be_rotated(one) ? 1 : 0;
        }
    }
    const bool the_controller_carries_no_bit = view.selection().bones.empty() && !view.selection().controller.empty();
    reading.translate_drawn = the_controller_carries_no_bit || reading.can_translate > 0;
    reading.rotate_drawn = the_controller_carries_no_bit || reading.can_rotate > 0;
    reading.families_drawn = (reading.translate_drawn ? 1 : 0) + (reading.rotate_drawn ? 1 : 0);
    return reading;
}

//   The screen geometry of one family: the request says where the pivot stands this frame and which space the local
//   axes are read in, and the one geometry function turns that into pixels.
session::GizmoHandleGeometry the_handle_geometry_of(const EditData &edit, const session::View &view, FrameIndex frame,
                                                    const ViewportSite &site, session::GizmoHandleMode mode) {
    session::GizmoHandleGeometry failed;
    if (!site.known()) {
        failed.error = "[FAIL] gizmo: the pixels used for the handles are " + std::to_string(site.width) + "x" +
                       std::to_string(site.height) +
                       " (both width and height must be > 0) - without a pixel pair there is no screen geometry";
        return failed;
    }
    if (view.selection().empty()) {
        failed.error =
            "[FAIL] gizmo hit: no bone is selected yet - the origin of the handle is the world position of that bone,"
            " pick/select a bone first and only then read the handles";
        return failed;
    }
    const std::size_t model = the_current_model(edit, view).index;
    const ModelAsset *asset = model < edit.models() ? the_asset_of(edit, model) : nullptr;
    const std::vector<ModelEvaluation> &rows = the_machine_of(edit, view, frame).poses_before_write_back();
    const CameraViewProjection matrices =
        camera_view_projection(the_camera_the_viewport_looks_through(edit, view, frame).camera, site.aspect());
    session::GizmoHitRequest request;
    request.view = matrices.view;
    request.projection = matrices.projection;
    request.width = site.width;
    request.height = site.height;
    request.mode = mode;
    if (!view.selection().controller.empty()) {
        Vec3 pivot;
        const MotionValue *motion = edit.motion_of(model);
        if (asset == nullptr || motion == nullptr || model >= rows.size() ||
            !controller_world_position(model, *asset, *motion, rows[model], frame, view.candidate(),
                                       view.selection().controller, &pivot)) {
            failed.error = "[FAIL] gizmo hit: the selected controller '" + view.selection().controller +
                           "' has no position on this frame";
            return failed;
        }
        request.pivot = pivot;
        if (view.gesture().grab_spec.space == session::GizmoSpace::Local)
            request.basis = view.gesture().drag_controller.parent_world;
        return session::gizmo_handle_geometry(request);
    }
    if (asset == nullptr || model >= rows.size()) {
        failed.error = "[FAIL] gizmo: the current model index " + std::to_string(model) +
                       " is out of range: the scene" + " has " + std::to_string(edit.models()) + " model instance(s)";
        return failed;
    }
    const int selected = view.selection().main_bone();
    const DeformSkeleton &skeleton = asset->skeleton;
    if (selected < 0 || static_cast<std::size_t>(selected) >= rows[model].bones.size() ||
        static_cast<std::size_t>(selected) >= skeleton.bones.size()) {
        failed.error = "[FAIL] gizmo hit: the selected bone index " + std::to_string(selected) + " is out of range";
        return failed;
    }
    request.pivot = the_world_position(rows[model].bones[static_cast<std::size_t>(selected)].world);
    if (view.gesture().grab_spec.space == session::GizmoSpace::Local) {
        const BoneIndex parent = skeleton.bones[static_cast<std::size_t>(selected)].parent;
        if (parent >= 0 && static_cast<std::size_t>(parent) < rows[model].bones.size())
            request.basis = quat_normalize(quat_from_mat4(rows[model].bones[static_cast<std::size_t>(parent)].world));
    }
    return session::gizmo_handle_geometry(request);
}

ViewCameraReading the_view_camera_of(const EditData &edit, const session::View &view, FrameIndex frame,
                                 const ViewportSite &site) {
    ViewCameraReading out;
    out.width = site.width;
    out.height = site.height;
    out.frame = static_cast<int>(frame);
    out.editor_camera = view.editor_camera().active;
    out.view_attached = view.attached();
    out.pivot = view.editor_camera().pivot;
    out.yaw = view.editor_camera().yaw;
    out.pitch = view.editor_camera().pitch;
    out.distance = view.editor_camera().distance;
    const session::SceneCamera looking = the_camera_the_viewport_looks_through(edit, view, frame);
    const session::SceneCamera scene = the_scene_camera_at(edit, view, frame);
    out.camera_source = looking.source;
    out.scene_camera_source = scene.source;
    if (site.known()) {
        const float aspect = site.aspect();
        out.assembly_camera_sha256 = session::scene_camera_matrix_sha256(looking.camera, aspect);
        const session::SceneCamera picking =
            the_camera_the_viewport_looks_through(edit, view, the_frame_the_gesture_stands_on(edit, view));
        out.picking_camera_sha256 = session::scene_camera_matrix_sha256(picking.camera, aspect);
        out.scene_camera_sha256 = session::scene_camera_matrix_sha256(scene.camera, aspect);
        out.cameras_matched =
            !out.assembly_camera_sha256.empty() && out.assembly_camera_sha256 == out.picking_camera_sha256;
    }
    return out;
}

CameraGizmoReading the_camera_gizmo_of(const EditData &edit, const session::View &view, FrameIndex frame,
                                   const ViewportSite &site) {
    CameraGizmoReading out;
    out.selected = view.selection().on_the_scene_camera;
    out.frame = static_cast<int>(frame);
    const session::SceneCamera scene = the_scene_camera_at(edit, view, frame);
    out.camera_source = scene.source;
    out.eye = scene.camera.eye;
    out.look_at = scene.camera.look_at;
    out.width = site.width;
    out.height = site.height;
    out.radius = session::kOuterRadiusLogicalPixels;
    if (!site.known()) {
        out.problem = "the real widget pixels of the viewport did not come with this call (now " +
                      std::to_string(site.width) + "x" + std::to_string(site.height) +
                      "): the gaze dot is a pixel and a radius, so it wants a pair of pixels";
        return out;
    }
    out.drawn = session::camera_gizmo_of(scene.camera, site.aspect(), out.selected).drawn &&
                session::the_camera_gizmo_is_drawn(view.editor_camera(), view.attached(), view.overlay());
    std::string error;
    if (!session::camera_gaze_pixel(the_camera_the_viewport_looks_through(edit, view, frame).camera,
                                    scene.camera.look_at, site.width, site.height, &out.pixel, &error)) {
        out.problem = "[FAIL] camera gizmo: " + error;
        return out;
    }
    out.ok = true;
    return out;
}

HandlesReading the_handles_of(const EditData &edit, const session::View &view, FrameIndex frame, const ViewportSite &site) {
    HandlesReading reading;
    reading.reading = the_families_to_draw(edit, view);
    if (reading.reading.translate_drawn) {
        reading.translate = the_handle_geometry_of(edit, view, frame, site, session::GizmoHandleMode::Translate);
        reading.reading.translate_drawn = reading.translate.ok;
    }
    if (reading.reading.rotate_drawn) {
        reading.rotate = the_handle_geometry_of(edit, view, frame, site, session::GizmoHandleMode::Rotate);
        reading.reading.rotate_drawn = reading.rotate.ok;
    }
    reading.reading.families_drawn = (reading.reading.translate_drawn ? 1 : 0) + (reading.reading.rotate_drawn ? 1 : 0);
    reading.view = the_view_camera_of(edit, view, frame, site);
    reading.camera = the_camera_gizmo_of(edit, view, frame, site);
    reading.edit_digest = edit.identity().hex();
    reading.dragging = view.gesture().dragging;
    return reading;
}

//   The two names this layer gives a graph it derived itself or found nowhere: the document's own origin cell answers
//   for the graphs a document carries, and these answer for the half this layer made.
constexpr const char *kTheGraphComesFromTheModel = "model";
constexpr const char *kTheGraphComesFromNowhere = "none";

ControllerValueReading the_controller_value_of(const EditData &edit, const session::View &view, std::size_t model,
                                           const std::string &name, FrameIndex frame) {
    ControllerValueReading out;
    out.name = name;
    out.frame = static_cast<int>(frame);
    out.kind = controller_kind_name(ControllerKind::Missing);
    if (model >= edit.models())
        return out;
    out.has_model = true;
    out.model = model;
    out.model_identity = the_model_identity_cell(edit, model);
    const ModelAsset *asset = the_asset_of(edit, model);
    const ModelValue *held = edit.model_at(model);
    if (asset == nullptr || held == nullptr)
        return out;
    const ControllerReading found = read_controller_value(*asset, held->motion(), name, frame);
    out.kind = controller_kind_name(found.place.kind);
    out.key = found.has_key;
    out.value = found.value;
    out.rotation = found.rotation;
    out.parent = found.parent_bone;
    out.rest = found.rest;
    out.shadowed = found.shadowed;
    out.motion_empty = held->motion().empty();
    return out;
}

//   The graph a model stands on, with the text it was made from: the document's own text is parsed once by that text's
//   identity, and the half a skeleton derives is derived once by the asset's file identity. Both cells live in the
//   store, and neither key is a pointer into a cache a later session could refill.
struct GraphCell {
    const IkConstraintGraph *graph = nullptr;
    std::string text;
    std::string source;
};

GraphCell the_constraint_graph_of(const EditData &edit, std::size_t model) {
    GraphCell out;
    DerivedStore &derived = the_derived_store();
    if (const GraphValue *carried = edit.graph_of(model); carried != nullptr && carried->present()) {
        const Identity key = carried->identity();
        if (derived.the_graph_parsed_for(key) == nullptr) {
            IkConstraintGraph parsed;
            std::string problem;
            if (!ik_constraint_graph_from_text(carried->text(), parsed, problem))
                return out;
            derived.note_the_graph_parsed_for(key, std::move(parsed));
        }
        out.graph = derived.the_graph_parsed_for(key);
        out.text = carried->text();
        out.source = carried->origin().empty() ? std::string(kTheGraphComesFromNowhere) : carried->origin();
        return out;
    }
    const ModelAsset *asset = the_asset_of(edit, model);
    if (asset == nullptr)
        return out;
    const std::string key = asset->key.text();
    if (derived.the_graph_derived_from(key) == nullptr) {
        std::vector<IkConstraint> constraints;
        IkDeriveReport report;
        std::string problem;
        std::shared_ptr<const IkConstraintGraph> made;
        std::string text;
        if (ik_derive_constraints(asset->skeleton, constraints, report, problem)) {
            IkConstraintGraph graph;
            ik_constraint_graph_capture_model(graph, asset->skeleton, asset->name);
            graph.constraints = constraints;
            text = ik_constraint_graph_to_text(graph);
            made = std::make_shared<const IkConstraintGraph>(std::move(graph));
        }
        derived.note_the_graph_derived_from(key, std::move(text), std::move(made));
    }
    const DerivedStore::DerivedGraphSlot *slot = derived.the_graph_derived_from(key);
    if (slot == nullptr || slot->graph == nullptr)
        return out;
    out.graph = slot->graph.get();
    out.text = slot->text;
    out.source = kTheGraphComesFromTheModel;
    return out;
}

ModelUsageReading the_model_usage_of(const EditData &edit, const session::View &view, FrameIndex frame,
                                 std::vector<std::string> *notes) {
    ModelUsageReading out;
    const SkeletonEvaluator &machine = the_machine_of(edit, view, frame);
    std::vector<Identity> identities;
    identities.reserve(edit.models());
    for (std::size_t model = 0; model < edit.models(); model++) {
        const ModelValue *held = edit.model_at(model);
        identities.push_back(held == nullptr ? Identity() : held->identity());
    }
    const std::vector<session::ModelUsageRow> rows = session::model_usage_rows(machine, identities, notes);
    const session::ModelUsageTotals totals = session::model_usage_totals(machine);
    out.rows = session::model_usage_rebuild_json(rows);
    out.columns = session::model_usage_rebuild_columns(rows, totals);
    out.runtime_builds = totals.runtime_builds;
    out.sampler_builds = totals.sampler_builds;
    out.skins = totals.skins;
    out.world_matrix_updates = totals.world_matrix_updates;
    out.after_physics_world_matrix_updates = totals.after_physics_world_matrix_updates;
    return out;
}

//   The bones of one frame written out as one JSON object per line, the temporary file renamed into place only once the
//   whole text is on disk: a half product is never left behind under the name the call asked for.
BonesReading the_bones_of(const EditData &edit, const session::View &view, const std::string &path,
                      const std::string &model_pin, const std::string &format) {
    BonesReading out;
    out.path = path;
    if (path.empty()) {
        out.problem = "the bone exit wants a PRODUCT PATH (the output= parameter of the dump_bones operator) - without"
                      " a path there is nothing to write; not one byte was written.";
        return out;
    }
    if (!format.empty() && format != "json") {
        out.problem = "the bone exit: --format '" + format +
                      "' is not the one shape this entry writes ('json'); not"
                      " one byte was written.";
        return out;
    }
    if (edit.models() == 0) {
        out.problem = "the bone exit: this scene holds no model - there is no skeleton to hand over (import a .pmx"
                      " first); not one byte was written.";
        return out;
    }
    const std::size_t model = the_current_model(edit, view).index;
    if (model >= edit.models()) {
        out.problem = "the bone exit " + json::quote(path) + ": the current model index " + std::to_string(model) +
                      " is out of range: the scene has " + std::to_string(edit.models()) +
                      " model instance(s) - not one byte was written.";
        return out;
    }
    const ModelValue *held = edit.model_at(model);
    const std::string standing = held == nullptr ? std::string() : held->record().source_path();
    if (!model_pin.empty() && model_pin != standing) {
        out.problem = "the bone exit " + json::quote(path) + ": --model names " + json::quote(model_pin) +
                      ", which is not the model this session stands on (" + json::quote(standing) +
                      "); this entry writes the bones of the frame this session stands on, so a different model"
                      " would describe a different skeleton. Not one byte was written.";
        return out;
    }
    const ModelAsset *asset = the_asset_of(edit, model);
    if (asset == nullptr) {
        out.problem = "the bone exit " + json::quote(path) +
                      ": the model this session stands on names no file this"
                      " session parsed, so there is no skeleton to write; not one byte was written.";
        return out;
    }
    const FrameIndex frame = the_frame_this_session_stands_on(edit, view);
    const std::vector<ModelEvaluation> &rows = the_machine_of(edit, view, frame).results();
    if (model >= rows.size()) {
        out.problem = "the bone exit " + json::quote(path) + ": the current model index " + std::to_string(model) +
                      " is out of range: the evaluator carries " + std::to_string(rows.size()) +
                      " result(s) - not one byte was written.";
        return out;
    }
    const DeformSkeleton &skeleton = asset->skeleton;
    if (rows[model].bones.size() != skeleton.bones.size()) {
        out.problem = "the bone exit " + json::quote(path) +
                      ": the evaluated result does not match the skeleton (the skeleton has " +
                      std::to_string(skeleton.bones.size()) + " bones, the evaluated result " +
                      std::to_string(rows[model].bones.size()) +
                      ") - that is a defect, not no-model (not one byte was written).";
        return out;
    }
    const std::vector<BonePose> &bones = rows[model].bones;
    std::string text;
    text.reserve(bones.size() * 200);
    for (std::size_t at = 0; at < bones.size(); at++) {
        text += "{\"frame\":";
        text += json::integer(frame);
        text += ",\"bone\":";
        text += json::quote(skeleton.bones[at].name);
        text += ",\"idx\":";
        text += json::integer(static_cast<long long>(at));
        text += ",\"m\":[";
        for (int k = 0; k < 16; k++) {
            if (k != 0)
                text += ",";
            text += json::number(bones[at].world.m[k]);
        }
        text += "]}\n";
    }
    const std::string digest = sha256_of_text(text);
    const std::string part_path = path + ".part";
    {
        std::ofstream file(std::filesystem::u8path(part_path), std::ios::binary | std::ios::trunc);
        if (!file) {
            out.problem = "the bone exit " + json::quote(path) + ": the temporary file " + json::quote(part_path) +
                          " cannot be opened for writing - not one byte was written.";
            return out;
        }
        file.write(text.data(), static_cast<std::streamsize>(text.size()));
        file.close();
        if (!file) {
            std::error_code cleanup_error;
            std::filesystem::remove(std::filesystem::u8path(part_path), cleanup_error);
            out.problem = "the bone exit " + json::quote(path) + ": writing to disk failed (the temporary file " +
                          json::quote(part_path) + " has been deleted - NO half product is left).";
            return out;
        }
    }
    std::error_code fs_error;
    std::filesystem::rename(std::filesystem::u8path(part_path), std::filesystem::u8path(path), fs_error);
    if (fs_error) {
        std::error_code cleanup_error;
        std::filesystem::remove(std::filesystem::u8path(part_path), cleanup_error);
        out.problem = "the bone exit " + json::quote(path) +
                      ": renaming the temporary file into the product failed: " + fs_error.message() +
                      " (the temporary file has been deleted - NO half product is left).";
        return out;
    }
    out.ok = true;
    out.frame = static_cast<int>(frame);
    out.bones = bones.size();
    out.bytes = text.size();
    out.sha256 = digest;
    return out;
}

}

AnswerNothing the_properties_of_the_selection(const Params &, const EditData &edit, const session::View &view,
                                              const session::EditStack &) {
    bind_the_assets(edit);
    const FrameIndex frame = the_frame_this_session_stands_on(edit, view);
    PropertiesReading reading;
    reading.pose = the_pose_of_one_bone(edit, view, frame, true);
    reading.computed = the_pose_of_one_bone(edit, view, frame, false);
    reading.morph = the_morph_weight_of(edit, view, frame);
    reading.camera = the_camera_framing_of(edit, view, frame);
    AnswerNothing answer;
    answer.reading.shape = AnswerShape::Properties;
    answer.reading.text = the_properties_text(reading);
    std::string line = std::string("properties: ") +
                       (reading.pose.ok ? "bone " + reading.pose.bone_name + " holds its seven cells"
                                        : "this frame answers no pose (" + reading.pose.problem + ")") +
                       (reading.morph.selected ? "; the selected morph reads " + std::to_string(reading.morph.weight)
                                               : std::string()) +
                       (reading.camera.selected ? "; the scene camera's framing is selected" : std::string()) +
                       "; this is a reading: not one accounting line was written";
    answer.log.assign(1, log_line(LogLevel::Ok, line));
    return answer;
}

//   The pixel pair this reading lays its handles out on is the pair the call hands over: a reading writes nothing, so it
//   cannot be the one that records where the pointer is.
AnswerNothing the_handles_over_the_selection(const Params &params, const EditData &edit, const session::View &view,
                                             const session::EditStack &) {
    ViewportSite site;
    bind_the_assets(edit);
    (void)param_integer(params, "handles", "width", &site.width);
    (void)param_integer(params, "handles", "height", &site.height);
    const FrameIndex frame = the_frame_this_session_stands_on(edit, view);
    const HandlesReading reading = the_handles_of(edit, view, frame, site);
    AnswerNothing answer;
    answer.reading.shape = AnswerShape::Handles;
    answer.reading.text = the_handles_text(reading);
    answer.log.assign(
        1, log_line(LogLevel::Ok, std::string("handles: ") + std::to_string(reading.reading.families_drawn) +
                                      " handle family(ies) are drawn over the selection (" +
                                      std::to_string(reading.reading.can_translate) + " bone(s) can translate, " +
                                      std::to_string(reading.reading.can_rotate) + " can rotate) on a " +
                                      std::to_string(site.width) + "x" + std::to_string(site.height) +
                                      " viewport; this is a reading: not one accounting line was written"));
    return answer;
}

AnswerNothing the_value_of_one_controller(const Params &params, const EditData &edit, const session::View &view,
                                          const session::EditStack &) {
    AnswerNothing answer;
    answer.reading.shape = AnswerShape::Text;
    std::size_t model = 0;
    std::string refusal;
    if (!the_model_a_call_names(edit, view, param_named(params, "model"), param_text(params, "model"), &model,
                                &refusal)) {
        answer.reading.text = the_controller_value_text(ControllerValueReading{});
        answer.refuse("controller_value: refusing: " + refusal + "; nothing was read");
        return answer;
    }
    FrameIndex frame = the_frame_this_session_stands_on(edit, view);
    const std::string frame_text = param_text(params, "frame");
    if (!frame_text.empty() && frame_text != "None") {
        int asked = 0;
        const std::string problem = param_integer(params, "controller_value", "frame", &asked);
        if (!problem.empty()) {
            answer.reading.text = the_controller_value_text(ControllerValueReading{});
            answer.refuse("controller_value: the frame '" + frame_text +
                          "' is not a whole number (or None for the frame this session stands on); nothing was read");
            return answer;
        }
        frame = static_cast<FrameIndex>(asked);
    }
    bind_the_assets(edit);
    const std::string name = param_text(params, "name");
    const ControllerValueReading reading = the_controller_value_of(edit, view, model, name, frame);
    answer.reading.text = the_controller_value_text(reading);
    answer.log.assign(
        1, log_line(LogLevel::Ok,
                    std::string("controller_value: ") +
                        (name.empty() ? std::string("this request named no controller (its"
                                                    " name cell was empty or None), so the"
                                                    " answer is 'missing': nothing in this"
                                                    " model or motion answers to a name nobody"
                                                    " named")
                                      : ("'" + name + "' at frame " + std::to_string(reading.frame) + " is " +
                                         reading.kind + " (key=" + (reading.key ? "true" : "false") +
                                         ", shadowed=" + (reading.shadowed ? "true" : "false") +
                                         ", motion_empty=" + (reading.motion_empty ? "true" : "false") + ")")) +
                        "; it is about " + the_model_cell(edit, the_asset_of(edit, model), model) +
                        "; this is a reading: it wrote nothing and changed nothing"));
    return answer;
}

AnswerNothing the_graph_of_one_model(const Params &params, const EditData &edit, const session::View &view,
                                     const session::EditStack &) {
    AnswerNothing answer;
    answer.reading.shape = AnswerShape::Text;
    std::size_t model = 0;
    std::string refusal;
    if (!the_model_a_call_names(edit, view, param_named(params, "model"), param_text(params, "model"), &model,
                                &refusal)) {
        answer.reading.text = the_ik_graph_text(IkGraphReading{});
        answer.refuse("ik_graph: refusing: " + refusal + "; nothing was read");
        return answer;
    }
    bind_the_assets(edit);
    IkGraphReading reading;
    reading.has_model = true;
    reading.model = model;
    reading.model_identity = the_model_identity_cell(edit, model);
    reading.model_reference = the_model_reference(edit, model);
    const ModelAsset *asset = the_asset_of(edit, model);
    reading.model_name = asset != nullptr ? asset->name : std::string();
    const ModelValue *held = edit.model_at(model);
    const GraphCell cell = the_constraint_graph_of(edit, model);
    reading.source = cell.source;
    if (cell.graph != nullptr && held != nullptr) {
        reading.has_graph = true;
        reading.constraints = cell.graph->constraints.size();
        reading.derived = cell.graph->count_with_source(IkConstraintSource::kModel);
        reading.generated = cell.graph->count_with_source(IkConstraintSource::kController);
        reading.driven_frames = ik_constraint_graph_driven_frames(*cell.graph, held->motion());
        reading.sha256 = cell.text.empty() ? std::string() : sha256_of_text(cell.text);
        //   Whether the graph still matches the model is a question about the skeleton, so it is answered only when this
        //   session parsed one: a graph read without its model is answered without that judgement.
        if (asset != nullptr)
            reading.matches_model = ik_constraint_graph_matches_model(*cell.graph, asset->skeleton, asset->name,
                                                                      held->motion(), reading.mismatch);
    }
    answer.reading.text = the_ik_graph_text(reading);
    answer.log.assign(
        1,
        log_line(LogLevel::Ok,
                 "ik_graph: model=" + std::to_string(reading.model) + " model_name=" + json::quote(reading.model_name) +
                     " model_reference=" + json::quote(reading.model_reference) +
                     " constraints=" + std::to_string(reading.constraints) +
                     " derived=" + std::to_string(reading.derived) + " generated=" + std::to_string(reading.generated) +
                     " driven_frames=" + std::to_string(reading.driven_frames) + " source=" + reading.source +
                     " sha256=" + reading.sha256 +
                     (reading.has_graph ? (" matches_model=" + std::string(reading.matches_model ? "yes" : "no") +
                                           (reading.mismatch.empty() ? std::string() : (" (" + reading.mismatch + ")")))
                                        : std::string(" (this model holds no constraint graph at all: nothing here"
                                                      " can take a frame over)")) +
                     " model_identity=" + reading.model_identity +
                     "; this is a reading: not one accounting line was written"));
    return answer;
}

AnswerNothing the_cost_of_each_model(const Params &, const EditData &edit, const session::View &view,
                                     const session::EditStack &) {
    bind_the_assets(edit);
    const FrameIndex frame = the_frame_this_session_stands_on(edit, view);
    std::vector<std::string> notes;
    const ModelUsageReading reading = the_model_usage_of(edit, view, frame, &notes);
    AnswerNothing answer;
    answer.reading.shape = AnswerShape::Text;
    answer.reading.text = the_model_usage_text(reading);
    answer.log.assign(
        1,
        log_line(LogLevel::Ok,
                 "model_usage: " + reading.columns +
                     " (what the rebuild of each model of this scene cost so far: the state it was built with and the"
                     " sampler bound to its motion - one row per model in scene order, with the two batch sums of those"
                     " rows; this is a reading: not one accounting line was written)"));
    answer.log.insert(answer.log.end(), notes.begin(), notes.end());
    return answer;
}

AnswerNothing the_bones_of_one_frame(const Params &params, const EditData &edit, const session::View &view,
                                     const session::EditStack &) {
    AnswerNothing answer;
    answer.reading.shape = AnswerShape::Text;
    bind_the_assets(edit);
    const BonesReading reading = the_bones_of(edit, view, param_text(params, "output"), param_text(params, "model"),
                                          param_text(params, "format"));
    answer.reading.text = the_bones_text(reading);
    if (!reading.ok) {
        answer.refuse("dump_bones: " + reading.problem);
        return answer;
    }
    answer.outputs.push_back(
        OperatorOutput{"bones", reading.path, static_cast<long long>(reading.bytes), reading.sha256});
    answer.log.assign(1, log_line(LogLevel::Ok, "the bone exit " + json::quote(reading.path) + ": frame " +
                                                    std::to_string(reading.frame) + ", " +
                                                    std::to_string(reading.bones) + " world matrices of the bones, " +
                                                    std::to_string(reading.bytes) + " bytes sha256=" + reading.sha256 +
                                                    "; that frame was computed by this layer's own evaluator, so it is"
                                                    " the skeleton the picture is drawn from; this is a reading: not"
                                                    " one accounting line was written"));
    return answer;
}

//   The face and the purity are read off the implementations, never written in a declaration: these lines are what
//   proves it. Every one of the six reads the three values and writes none of them.
static_assert(writes_of_the_implementation<decltype(&the_properties_of_the_selection)>.empty());
static_assert(writes_of_the_implementation<decltype(&the_handles_over_the_selection)>.empty());
static_assert(writes_of_the_implementation<decltype(&the_value_of_one_controller)>.empty());
static_assert(writes_of_the_implementation<decltype(&the_graph_of_one_model)>.empty());
static_assert(writes_of_the_implementation<decltype(&the_cost_of_each_model)>.empty());
static_assert(writes_of_the_implementation<decltype(&the_bones_of_one_frame)>.empty());
static_assert(!touches_the_state_of_the_implementation<decltype(&the_properties_of_the_selection)>);
static_assert(!touches_the_state_of_the_implementation<decltype(&the_handles_over_the_selection)>);
static_assert(!touches_the_state_of_the_implementation<decltype(&the_value_of_one_controller)>);
static_assert(!touches_the_state_of_the_implementation<decltype(&the_graph_of_one_model)>);
static_assert(!touches_the_state_of_the_implementation<decltype(&the_cost_of_each_model)>);
static_assert(!touches_the_state_of_the_implementation<decltype(&the_bones_of_one_frame)>);

namespace {

template <class Implementation>
Operator a_rig_reading(const char *name, OperatorVisibility visibility, Implementation run) {
    Operator op{name, visibility};
    op.set_the_implementation(run);
    return op;
}

const char *const kTheModelThisCallNames =
    "which model this call is about, by the identity the readings report (#3); left out (or None) means the model this"
    " session is on. A position is not an identity, and a name no model of this scene carries is refused by name";

}

void register_the_rig_family() {
    Operator properties = a_rig_reading("properties", OperatorVisibility::Internal, the_properties_of_the_selection);
    properties.summary =
        "the numbers the properties panel shows for the selection at this frame, read now: the selected bone's seven"
        " cells (as they stand, and only if this frame has been computed), the selected morph's weight, and the scene"
        " camera's framing. Reading them assembles nothing: a frame that has not been computed says so instead";
    add_operator(properties);

    Operator handles = a_rig_reading("handles", OperatorVisibility::Internal, the_handles_over_the_selection);
    handles.summary =
        "the handles drawn over the selection at this frame, read now: which families are drawn, the screen-space"
        " geometry of each family (its pivot, every candidate's two points and radius, and whether it is degenerate),"
        " the camera gizmo drawn over the scene camera, and the camera this viewport lays the frame out by. It takes"
        " the pixel pair of the viewport it is asked about, and writes nothing";
    handles.params = {
        OperatorParam{"width", false, "the viewport's width in real widget pixels", "", ParamType::Integer},
        OperatorParam{"height", false, "the viewport's height in real widget pixels", "", ParamType::Integer}};
    add_operator(handles);

    Operator controller_value =
        a_rig_reading("controller_value", OperatorVisibility::Visible, the_value_of_one_controller);
    controller_value.summary =
        "what a name is and where its value lives, read now: bone / controller / missing, whether this frame carries"
        " that controller's own key, the value this frame (for a controller: the offset from its captured rest, in the"
        " parent bone's space; for a bone: the bone key's translation), its rotation, the parent bone the captured"
        " position lives in, the rest itself, whether the name is a bone that also carries a controller track (two"
        " sources - the bone key is the one read), and whether this motion has any key at all";
    controller_value.params = {
        OperatorParam{"name", false,
                      "the controller name to ask about: a bone's own name, or the name of a controller the motion"
                      " holds. An empty name (or None) is answered as missing - nothing answers to a name nobody named",
                      "", ParamType::Text},
        OperatorParam{"frame", false,
                      "the frame this answer is about, as a whole number, or None for the frame this session stands on",
                      "", ParamType::Integer},
        OperatorParam{"model", false, kTheModelThisCallNames, "", ParamType::Text}};
    add_operator(controller_value);

    Operator ik_graph = a_rig_reading("ik_graph", OperatorVisibility::Visible, the_graph_of_one_model);
    ik_graph.summary =
        "the constraint graph the model this call names stands on, read now: how many constraints it has, how many of"
        " them came from the model's own PMX IK, how many were generated from controllers, how many frames this motion"
        " drives through one of the graph's controllers, and where the graph came from (none / model / project / file /"
        " controller)";
    ik_graph.params = {OperatorParam{"model", false, kTheModelThisCallNames, "", ParamType::Text}};
    add_operator(ik_graph);

    Operator model_usage = a_rig_reading("model_usage", OperatorVisibility::Visible, the_cost_of_each_model);
    model_usage.summary =
        "what rebuilding each model of this scene cost so far, read now: the state it was built with and the sampler"
        " bound to its motion, one row per model in scene order, with the two batch sums of those rows. The rows are"
        " the evaluator's own account, and the skin path's count is not one of them";
    add_operator(model_usage);

    Operator dump_bones = a_rig_reading("dump_bones", OperatorVisibility::Visible, the_bones_of_one_frame);
    dump_bones.summary =
        "write the bones of the frame this session stands on, computed by this layer's own evaluator: one JSON object"
        " per bone, carrying that bone's world matrix. It writes the product and nothing else: dump_bones(model, output,"
        " format)";
    dump_bones.params = {
        OperatorParam{"model", false,
                      "the model this session stands on, as a pin: it only accepts a value that is that model, and a"
                      " value that is not is refused by name",
                      "", ParamType::Text},
        OperatorParam{"output", true,
                      "output file (JSONL): the bones of the frame this session stands on, written by this layer's own"
                      " evaluator",
                      "", ParamType::Text},
        OperatorParam{"format", false, "json, the one shape this entry writes; any other value is refused by name",
                      "json", ParamType::Text}};
    add_operator(dump_bones);
}

}
}
