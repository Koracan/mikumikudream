#include "operators/rig_family.h"

#include "core/editor_camera.h"
#include "core/log_line.h"
#include "eval/ik_apply.h"
#include "eval/ik_constraint_graph.h"
#include "eval/motion_edit.h"
#include "io/json_writer.h"
#include "operators/derived_store.h"
#include "operators/gizmo_machine_detail.h"
#include "operators/model_graphs.h"
#include "operators/operator.h"
#include "operators/registry.h"
#include "operators/answer.h"
#include "operators/reading_text.h"
#include "operators/values.h"
#include "report/digest.h"
#include "session/model_assets.h"
#include "operators/model_usage_cells.h"
#include "operators/picture.h"
#include "operators/scene_camera.h"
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

using namespace gizmo_detail;

namespace {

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
    //   The evaluation is asked for instead of the pose cache: a candidate of this frame moves the key that cache is
    //   held under, so a check made before the ask would answer that this frame was never computed and the weight would
    //   go blank exactly while it is being typed.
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
    const values::SceneCamera scene = the_scene_camera_at(edit, view, frame);
    out.source = scene.source;
    out.look_at = scene.camera.look_at;
    out.angle = scene.camera.angle;
    out.distance = scene.camera.distance;
    out.fov_degrees = scene.camera.fov_degrees;
    out.perspective = scene.camera.perspective;
    return out;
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
    const values::SceneCamera looking = the_camera_the_viewport_looks_through(edit, view, frame);
    const values::SceneCamera scene = the_scene_camera_at(edit, view, frame);
    out.camera_source = looking.source;
    out.scene_camera_source = scene.source;
    if (site.known()) {
        const float aspect = site.aspect();
        out.assembly_camera_sha256 = values::scene_camera_matrix_sha256(looking.camera, aspect);
        const values::SceneCamera picking =
            the_camera_the_viewport_looks_through(edit, view, the_frame_the_gesture_stands_on(edit, view));
        out.picking_camera_sha256 = values::scene_camera_matrix_sha256(picking.camera, aspect);
        out.scene_camera_sha256 = values::scene_camera_matrix_sha256(scene.camera, aspect);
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
    const values::SceneCamera scene = the_scene_camera_at(edit, view, frame);
    out.camera_source = scene.source;
    out.eye = scene.camera.eye;
    out.look_at = scene.camera.look_at;
    out.width = site.width;
    out.height = site.height;
    out.radius = values::kOuterRadiusLogicalPixels;
    if (!site.known()) {
        out.problem = "the real widget pixels of the viewport did not come with this call (now " +
                      std::to_string(site.width) + "x" + std::to_string(site.height) +
                      "): the gaze dot is a pixel and a radius, so it wants a pair of pixels";
        return out;
    }
    out.drawn = values::camera_gizmo_of(scene.camera, site.aspect(), out.selected).drawn &&
                values::the_camera_gizmo_is_drawn(view.editor_camera(), view.attached(), view.overlay());
    std::string error;
    if (!session::camera_gaze_pixel(the_camera_the_viewport_looks_through(edit, view, frame).camera,
                                    scene.camera.look_at, site.width, site.height, &out.pixel, &error)) {
        out.problem = "[FAIL] camera gizmo: " + error;
        return out;
    }
    out.ok = true;
    return out;
}

}

HandlesReading the_handles_of(const EditData &edit, const session::View &view, FrameIndex frame,
                              const ViewportSite &site) {
    HandlesReading reading;
    reading.reading = the_families_to_draw(edit, view);
    if (reading.reading.translate_drawn) {
        reading.translate = the_handle_geometry_of(edit, view, frame, site, values::GizmoHandleMode::Translate);
        reading.reading.translate_drawn = reading.translate.ok;
    }
    if (reading.reading.rotate_drawn) {
        reading.rotate = the_handle_geometry_of(edit, view, frame, site, values::GizmoHandleMode::Rotate);
        reading.reading.rotate_drawn = reading.rotate.ok;
    }
    reading.reading.families_drawn = (reading.reading.translate_drawn ? 1 : 0) + (reading.reading.rotate_drawn ? 1 : 0);
    reading.view = the_view_camera_of(edit, view, frame, site);
    reading.camera = the_camera_gizmo_of(edit, view, frame, site);
    reading.edit_digest = edit.identity().hex();
    reading.dragging = view.gesture().dragging;
    return reading;
}

namespace {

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
    const std::vector<values::ModelUsageRow> rows = values::model_usage_rows(machine, identities, notes);
    const values::ModelUsageTotals totals = values::model_usage_totals(machine);
    out.rows = values::model_usage_rebuild_json(rows);
    out.columns = values::model_usage_rebuild_columns(rows, totals);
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

Answer the_properties_of_the_selection(const Params &, const EditData &edit, const session::View &view,
                                       const session::EditStack &) {
    bind_the_assets(edit);
    const FrameIndex frame = the_frame_this_session_stands_on(edit, view);
    PropertiesReading reading;
    reading.pose = the_pose_of_one_bone(edit, view, frame, true);
    reading.computed = the_pose_of_one_bone(edit, view, frame, false);
    reading.morph = the_morph_weight_of(edit, view, frame);
    reading.camera = the_camera_framing_of(edit, view, frame);
    Answer answer;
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

//   The pixel pair this reading lays its handles out on is the pair the call itself names: the canvas belongs to the
//   front end that asked, and this layer reaches no widget.
Answer the_handles_over_the_selection(const Params &params, const EditData &edit, const session::View &view,
                                      const session::EditStack &) {
    Answer answer;
    answer.reading.shape = AnswerShape::Handles;
    std::string no_canvas;
    const ViewportSite site = the_canvas_a_call_names(params, "handles", &no_canvas);
    if (!no_canvas.empty()) {
        answer.reading.text = the_handles_text(HandlesReading{});
        answer.refuse(no_canvas);
        return answer;
    }
    bind_the_assets(edit);
    const FrameIndex frame = the_frame_this_session_stands_on(edit, view);
    const HandlesReading reading = the_handles_of(edit, view, frame, site);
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

Answer the_value_of_one_controller(const Params &params, const EditData &edit, const session::View &view,
                                   const session::EditStack &) {
    Answer answer;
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

Answer the_graph_of_one_model(const Params &params, const EditData &edit, const session::View &view,
                              const session::EditStack &) {
    Answer answer;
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

Answer the_cost_of_each_model(const Params &, const EditData &edit, const session::View &view,
                              const session::EditStack &) {
    bind_the_assets(edit);
    const FrameIndex frame = the_frame_this_session_stands_on(edit, view);
    std::vector<std::string> notes;
    const ModelUsageReading reading = the_model_usage_of(edit, view, frame, &notes);
    Answer answer;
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

Answer the_bones_of_one_frame(const Params &params, const EditData &edit, const session::View &view,
                              const session::EditStack &) {
    Answer answer;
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
    properties.answer_data =
        AnswerData{"the numbers the properties panel shows for the selection at this frame",
                   {{"pose",
                     DataType::Object,
                     false,
                     {{"ok", DataType::Boolean},
                      {"frame", DataType::Integer},
                      {"bone", DataType::Integer},
                      {"bone_name", DataType::Text},
                      {"translation", DataType::List, false, {}, "three numbers of the bone key's translation"},
                      {"rotation", DataType::List, false, {}, "four numbers of the bone key's rotation quaternion"},
                      {"can_translate", DataType::Boolean},
                      {"can_rotate", DataType::Boolean},
                      {"problem", DataType::Text}}},
                    {"computed_pose",
                     DataType::Object,
                     false,
                     {{"ok", DataType::Boolean},
                      {"frame", DataType::Integer},
                      {"bone", DataType::Integer},
                      {"bone_name", DataType::Text},
                      {"translation", DataType::List, false, {}, "three numbers of the bone key's translation"},
                      {"rotation", DataType::List, false, {}, "four numbers of the bone key's rotation quaternion"},
                      {"can_translate", DataType::Boolean},
                      {"can_rotate", DataType::Boolean},
                      {"problem", DataType::Text}}},
                    {"morph",
                     DataType::Object,
                     false,
                     {{"ok", DataType::Boolean},
                      {"selected", DataType::Boolean},
                      {"index", DataType::Integer},
                      {"morph", DataType::Text},
                      {"frame", DataType::Integer},
                      {"weight", DataType::Number},
                      {"problem", DataType::Text}}},
                    {"camera",
                     DataType::Object,
                     false,
                     {{"selected", DataType::Boolean},
                      {"frame", DataType::Integer},
                      {"source", DataType::Text},
                      {"look_at", DataType::List, false, {}, "three numbers: where the scene camera looks"},
                      {"angle", DataType::List, false, {}, "three numbers: how the scene camera is turned"},
                      {"distance", DataType::Number},
                      {"fov_degrees", DataType::Number},
                      {"perspective", DataType::Boolean}}}}};
    add_operator(properties);

    Operator handles = a_rig_reading("handles", OperatorVisibility::Internal, the_handles_over_the_selection);
    handles.summary =
        "the handles drawn over the selection at this frame, read now: which families are drawn, the screen-space"
        " geometry of each family (its pivot, every candidate's two points and radius, and whether it is degenerate),"
        " the camera gizmo drawn over the scene camera, and the camera this viewport lays the frame out by. It reads"
        " the pixel pair the call itself names (the window reads it off its own viewport widget, a script declares its"
        " own), and writes nothing";
    handles.params = {OperatorParam{"width", false, the_width_parameter_summary(), "", ParamType::Integer, false},
                      OperatorParam{"height", false, the_height_parameter_summary(), "", ParamType::Integer, false}};
    handles.answer_data = AnswerData{
        "the handles drawn over the selection, the camera this viewport lays the frame out by, and the camera gizmo",
        {{"selected", DataType::Integer},
         {"can_translate", DataType::Integer},
         {"can_rotate", DataType::Integer},
         {"families_drawn", DataType::Integer},
         {"translate_drawn", DataType::Boolean},
         {"rotate_drawn", DataType::Boolean},
         {"translate",
          DataType::Object,
          false,
          {{"ok", DataType::Boolean},
           {"error", DataType::Text},
           {"mode", DataType::Text},
           {"width", DataType::Integer},
           {"height", DataType::Integer},
           {"pivot_screen", DataType::List, false, {}, "two numbers: where the family's pivot stands on screen"},
           {"degenerate_count", DataType::Integer},
           {"candidates",
            DataType::List,
            false,
            {{"handle", DataType::Text},
             {"screen_a", DataType::List, false, {}, "two numbers: the candidate's first screen point"},
             {"screen_b", DataType::List, false, {}, "two numbers: the candidate's second screen point"},
             {"radius", DataType::Number},
             {"degenerate", DataType::Boolean}}}}},
         {"rotate",
          DataType::Object,
          false,
          {{"ok", DataType::Boolean},
           {"error", DataType::Text},
           {"mode", DataType::Text},
           {"width", DataType::Integer},
           {"height", DataType::Integer},
           {"pivot_screen", DataType::List, false, {}, "two numbers: where the family's pivot stands on screen"},
           {"degenerate_count", DataType::Integer},
           {"candidates",
            DataType::List,
            false,
            {{"handle", DataType::Text},
             {"screen_a", DataType::List, false, {}, "two numbers: the candidate's first screen point"},
             {"screen_b", DataType::List, false, {}, "two numbers: the candidate's second screen point"},
             {"radius", DataType::Number},
             {"degenerate", DataType::Boolean}}}}},
         {"editor_camera", DataType::Boolean},
         {"view_attached", DataType::Boolean},
         {"view_frame", DataType::Integer},
         {"camera_source", DataType::Text},
         {"scene_camera_source", DataType::Text},
         {"pivot", DataType::List, false, {}, "three numbers of the pivot the handles stand on"},
         {"yaw", DataType::Number},
         {"pitch", DataType::Number},
         {"distance", DataType::Number},
         {"assembly_camera_sha256", DataType::Text},
         {"picking_camera_sha256", DataType::Text},
         {"view_scene_camera_sha256", DataType::Text},
         {"cameras_matched", DataType::Boolean},
         {"camera_gizmo_selected", DataType::Boolean},
         {"camera_gizmo_drawn", DataType::Boolean},
         {"camera_gizmo_frame", DataType::Integer},
         {"camera_gizmo_ok", DataType::Boolean},
         {"camera_gizmo_problem", DataType::Text},
         {"dragging", DataType::Boolean},
         {"camera_gizmo_pixel", DataType::List, false, {}, "two numbers: the pixel the camera's gaze dot stands on"},
         {"camera_gizmo_radius", DataType::Number},
         {"edit_digest", DataType::Text}}};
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
    controller_value.answer_data =
        AnswerData{"what one name is and where its value lives at one frame",
                   {{"has_model", DataType::Boolean},
                    {"model", DataType::Integer},
                    {"model_identity", DataType::Text},
                    {"kind", DataType::Text},
                    {"name", DataType::Text},
                    {"frame", DataType::Integer},
                    {"key", DataType::Boolean},
                    {"value", DataType::List, false, {}, "three numbers: the offset this frame reads"},
                    {"rotation", DataType::List, false, {}, "four numbers of the rotation quaternion"},
                    {"parent", DataType::Text},
                    {"rest", DataType::List, false, {}, "three numbers: the captured rest position"},
                    {"shadowed", DataType::Boolean},
                    {"motion_empty", DataType::Boolean}}};
    add_operator(controller_value);

    Operator ik_graph = a_rig_reading("ik_graph", OperatorVisibility::Visible, the_graph_of_one_model);
    ik_graph.summary =
        "the constraint graph the model this call names stands on, read now: how many constraints it has, how many of"
        " them came from the model's own PMX IK, how many were generated from controllers, how many frames this motion"
        " drives through one of the graph's controllers, and where the graph came from (none / model / project / file /"
        " controller)";
    ik_graph.params = {OperatorParam{"model", false, kTheModelThisCallNames, "", ParamType::Text}};
    ik_graph.answer_data = AnswerData{"the constraint graph the model this call names stands on",
                                      {{"has_model", DataType::Boolean},
                                       {"model", DataType::Integer},
                                       {"model_identity", DataType::Text},
                                       {"model_name", DataType::Text},
                                       {"model_reference", DataType::Text},
                                       {"has_graph", DataType::Boolean},
                                       {"constraints", DataType::Integer},
                                       {"derived", DataType::Integer},
                                       {"generated", DataType::Integer},
                                       {"driven_frames", DataType::Integer},
                                       {"source", DataType::Text},
                                       {"sha256", DataType::Text},
                                       {"matches_model", DataType::Boolean},
                                       {"mismatch", DataType::Text}}};
    add_operator(ik_graph);

    Operator model_usage = a_rig_reading("model_usage", OperatorVisibility::Visible, the_cost_of_each_model);
    model_usage.summary =
        "what rebuilding each model of this scene cost so far, read now: the state it was built with and the sampler"
        " bound to its motion, one row per model in scene order, with the two batch sums of those rows. The rows are"
        " the evaluator's own account, and the skin path's count is not one of them";
    model_usage.answer_data = AnswerData{
        "what rebuilding each model of this scene cost so far, plus the sums of those rows",
        {{"model_usage_rows", DataType::Text, false, {}, "one JSON array of rows, as the panel's own product"},
         {"columns", DataType::Text},
         {"runtime_builds", DataType::Integer},
         {"sampler_builds", DataType::Integer},
         {"skins", DataType::Integer},
         {"world_matrix_updates", DataType::Integer},
         {"after_physics_world_matrix_updates", DataType::Integer}}};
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
    dump_bones.answer_data = AnswerData{"what the bone exit wrote, where, and the digest of those bytes",
                                        {{"ok", DataType::Boolean},
                                         {"frame", DataType::Integer},
                                         {"bones", DataType::Integer},
                                         {"bytes", DataType::Integer},
                                         {"sha256", DataType::Text},
                                         {"path", DataType::Text},
                                         {"problem", DataType::Text}}};
    add_operator(dump_bones);
}

}
}
