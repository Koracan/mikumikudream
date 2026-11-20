#include "operators/rig_family.h"

#include "core/editor_camera.h"
#include "core/path_text.h"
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
const SkeletonEvaluator &machine_of(const EditData &edit, const session::View &view, FrameIndex frame) {
    DerivedStore &derived = derived_store();
    derived.pose_at(edit, view, frame);
    return *derived.rig_machine();
}

bool pose_answers_this_frame(const EditData &edit, const session::View &view, FrameIndex frame) {
    return derived_store().pose_stands_at(edit.identity(), view.frame_key(), frame);
}

//   The two permission bits this bone carries, read where the gesture reads them: one judgement, so the panel and the
//   g / r gesture can never disagree about what a bone may do.
void name_the_cells_this_bone_can_hold(const ModelAsset &asset, int bone, PoseReading *pose) {
    if (bone < 0 || static_cast<std::size_t>(bone) >= asset.skeleton.bones.size())
        return;
    const Bone &one = asset.skeleton.bones[static_cast<std::size_t>(bone)];
    pose->can_translate = session::gesture_applies_to(one, false);
    pose->can_rotate = session::gesture_applies_to(one, true);
}

Vec3 world_position(const Mat4 &matrix) { return Vec3{matrix.m[3], matrix.m[7], matrix.m[11]}; }

//   One bone's seven cells: the translation and the rotation its keys carry, read in key space, which is the space the
//   panel writes them back in.
PoseReading pose_of_one_bone(const EditData &edit, const session::View &view, FrameIndex frame,
                             bool the_frame_has_to_be_computed) {
    PoseReading pose;
    pose.frame = static_cast<int>(frame);
    pose.bone = view.selection().main_bone();
    if (edit.models() == 0) {
        pose.problem = "this scene holds no model - a pose is one model's bone at this frame, so there is no bone to"
                       " read here (import a PMX, or open a project that carries one)";
        return pose;
    }
    const std::size_t model = current_model(edit, view).index;
    const ModelAsset *asset = model < edit.models() ? asset_of(edit, model) : nullptr;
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
    if (!the_frame_has_to_be_computed && !pose_answers_this_frame(edit, view, frame)) {
        pose.problem = "this frame has not been computed yet (the picture is assembled for it later; the fields show"
                       " the last computed frame until then)";
        return pose;
    }
    const std::vector<ModelEvaluation> &rows = machine_of(edit, view, frame).poses_before_write_back();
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
MorphWeightReading morph_weight_of(const EditData &edit, const session::View &view, FrameIndex frame) {
    MorphWeightReading out;
    out.frame = static_cast<int>(frame);
    if (edit.models() == 0) {
        out.problem = "this scene holds no model - a morph weight is one model's morph at this frame, so there is no"
                      " weight to read here (import a PMX, or open a project that carries one)";
        return out;
    }
    const std::size_t model = current_model(edit, view).index;
    const ModelAsset *asset = model < edit.models() ? asset_of(edit, model) : nullptr;
    const std::vector<int> selected = selected_morph_indices(view, asset);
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
    const std::vector<ModelEvaluation> &rows = machine_of(edit, view, frame).results();
    if (model >= rows.size() || static_cast<std::size_t>(out.index) >= rows[model].morph_weights.size()) {
        out.problem = "the evaluated pose of frame " + std::to_string(frame) + " carries no weight for morph #" +
                      std::to_string(out.index);
        return out;
    }
    out.ok = true;
    out.weight = rows[model].morph_weights[static_cast<std::size_t>(out.index)];
    return out;
}

CameraFramingReading camera_framing_of(const EditData &edit, const session::View &view, FrameIndex frame) {
    CameraFramingReading out;
    out.selected = view.selection().on_the_scene_camera;
    out.frame = static_cast<int>(frame);
    const values::SceneCamera scene = scene_camera_at(edit, view, frame);
    out.source = scene.source;
    out.look_at = scene.camera.look_at;
    out.angle = scene.camera.angle;
    out.distance = scene.camera.distance;
    out.fov_degrees = scene.camera.fov_degrees;
    out.perspective = scene.camera.perspective;
    return out;
}

ViewCameraReading view_camera_of(const EditData &edit, const session::View &view, FrameIndex frame,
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
    const values::SceneCamera looking = camera_the_viewport_looks_through(edit, view, frame);
    const values::SceneCamera scene = scene_camera_at(edit, view, frame);
    out.camera_source = looking.source;
    out.scene_camera_source = scene.source;
    if (site.known()) {
        const float aspect = site.aspect();
        out.assembly_camera_sha256 = values::scene_camera_matrix_sha256(looking.camera, aspect);
        const values::SceneCamera picking =
            camera_the_viewport_looks_through(edit, view, frame_the_gesture_stands_on(edit, view));
        out.picking_camera_sha256 = values::scene_camera_matrix_sha256(picking.camera, aspect);
        out.scene_camera_sha256 = values::scene_camera_matrix_sha256(scene.camera, aspect);
        out.cameras_matched =
            !out.assembly_camera_sha256.empty() && out.assembly_camera_sha256 == out.picking_camera_sha256;
    }
    return out;
}

CameraGizmoReading camera_gizmo_of(const EditData &edit, const session::View &view, FrameIndex frame,
                                   const ViewportSite &site) {
    CameraGizmoReading out;
    out.selected = view.selection().on_the_scene_camera;
    out.frame = static_cast<int>(frame);
    const values::SceneCamera scene = scene_camera_at(edit, view, frame);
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
                values::camera_gizmo_is_drawn(view.editor_camera(), view.attached(), view.overlay());
    std::string error;
    if (!session::camera_gaze_pixel(camera_the_viewport_looks_through(edit, view, frame).camera, scene.camera.look_at,
                                    site.width, site.height, &out.pixel, &error)) {
        out.problem = "camera gizmo: " + error;
        return out;
    }
    out.ok = true;
    return out;
}

}

HandlesReading handles_of(const EditData &edit, const session::View &view, FrameIndex frame, const ViewportSite &site) {
    HandlesReading reading;
    reading.reading = families_to_draw(edit, view);
    if (reading.reading.translate_drawn) {
        reading.translate = handle_geometry_of(edit, view, frame, site, values::GizmoHandleMode::Translate);
        reading.reading.translate_drawn = reading.translate.ok;
    }
    if (reading.reading.rotate_drawn) {
        reading.rotate = handle_geometry_of(edit, view, frame, site, values::GizmoHandleMode::Rotate);
        reading.reading.rotate_drawn = reading.rotate.ok;
    }
    reading.reading.families_drawn = (reading.reading.translate_drawn ? 1 : 0) + (reading.reading.rotate_drawn ? 1 : 0);
    reading.view = view_camera_of(edit, view, frame, site);
    reading.camera = camera_gizmo_of(edit, view, frame, site);
    reading.edit_digest = edit.identity().hex();
    reading.dragging = view.gesture().dragging;
    return reading;
}

namespace {

ControllerValueReading controller_value_of(const EditData &edit, const session::View &view, std::size_t model,
                                           const std::string &name, FrameIndex frame) {
    ControllerValueReading out;
    out.name = name;
    out.frame = static_cast<int>(frame);
    out.kind = controller_kind_name(ControllerKind::Missing);
    if (model >= edit.models())
        return out;
    out.has_model = true;
    out.model = model;
    out.model_identity = model_identity_cell(edit, model);
    const ModelAsset *asset = asset_of(edit, model);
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

ModelUsageReading model_usage_of(const EditData &edit, const session::View &view, FrameIndex frame,
                                 std::vector<std::string> *notes) {
    ModelUsageReading out;
    const SkeletonEvaluator &machine = machine_of(edit, view, frame);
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
BonesReading bones_of(const EditData &edit, const session::View &view, const std::string &path,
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
    const std::size_t model = current_model(edit, view).index;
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
    const ModelAsset *asset = asset_of(edit, model);
    if (asset == nullptr) {
        out.problem = "the bone exit " + json::quote(path) +
                      ": the model this session stands on names no file this"
                      " session parsed, so there is no skeleton to write; not one byte was written.";
        return out;
    }
    const FrameIndex frame = frame_this_session_stands_on(edit, view);
    const std::vector<ModelEvaluation> &rows = machine_of(edit, view, frame).results();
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
        std::ofstream file(from_utf8(part_path), std::ios::binary | std::ios::trunc);
        if (!file) {
            out.problem = "the bone exit " + json::quote(path) + ": the temporary file " + json::quote(part_path) +
                          " cannot be opened for writing - not one byte was written.";
            return out;
        }
        file.write(text.data(), static_cast<std::streamsize>(text.size()));
        file.close();
        if (!file) {
            std::error_code cleanup_error;
            std::filesystem::remove(from_utf8(part_path), cleanup_error);
            out.problem = "the bone exit " + json::quote(path) + ": writing to disk failed (the temporary file " +
                          json::quote(part_path) + " has been deleted - NO half product is left).";
            return out;
        }
    }
    std::error_code fs_error;
    std::filesystem::rename(from_utf8(part_path), from_utf8(path), fs_error);
    if (fs_error) {
        std::error_code cleanup_error;
        std::filesystem::remove(from_utf8(part_path), cleanup_error);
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

//   One bone's seven cells: which bone it is, the translation and the rotation its key carries, the two bits that say
//   whether a gesture may move it at all, and why the frame answered nothing when it did not.
void write_the_pose_data(OperatorData data, const PoseReading &pose) {
    data.key("ok").truth(pose.ok);
    data.key("frame").integer(pose.frame);
    data.key("bone").integer(pose.bone);
    data.key("bone_name").text(pose.bone_name);
    data.key("translation").begin_array().number(pose.tx).number(pose.ty).number(pose.tz).end_array();
    data.key("rotation").begin_array().number(pose.rx).number(pose.ry).number(pose.rz).number(pose.rw).end_array();
    data.key("can_translate").truth(pose.can_translate);
    data.key("can_rotate").truth(pose.can_rotate);
    data.key("problem").text(pose.problem);
}

void write_the_morph_weight_data(OperatorData data, const MorphWeightReading &morph) {
    data.key("ok").truth(morph.ok);
    data.key("selected").truth(morph.selected);
    data.key("index").integer(morph.index);
    data.key("morph").text(morph.morph);
    data.key("frame").integer(morph.frame);
    data.key("weight").number(morph.weight);
    data.key("problem").text(morph.problem);
}

void write_the_camera_framing_data(OperatorData data, const CameraFramingReading &camera) {
    data.key("selected").truth(camera.selected);
    data.key("frame").integer(camera.frame);
    data.key("source").text(camera.source);
    data.key("look_at")
        .begin_array()
        .number(camera.look_at.x)
        .number(camera.look_at.y)
        .number(camera.look_at.z)
        .end_array();
    data.key("angle").begin_array().number(camera.angle.x).number(camera.angle.y).number(camera.angle.z).end_array();
    data.key("distance").number(camera.distance);
    data.key("fov_degrees").number(camera.fov_degrees);
    data.key("perspective").truth(camera.perspective);
}

void write_the_properties_data(OperatorData data, const PropertiesReading &reading) {
    data.key("pose").begin_object();
    write_the_pose_data(data, reading.pose);
    data.end_object();
    data.key("computed_pose").begin_object();
    write_the_pose_data(data, reading.computed);
    data.end_object();
    data.key("morph").begin_object();
    write_the_morph_weight_data(data, reading.morph);
    data.end_object();
    data.key("camera").begin_object();
    write_the_camera_framing_data(data, reading.camera);
    data.end_object();
}

//   One family of handles: whether it was laid out at all, why not, the pixel pair it was laid out on, where its pivot
//   stands on that screen, and one object per candidate with the two screen points it is drawn between.
void write_the_handle_family_data(OperatorData data, const values::GizmoHandleGeometry &family) {
    data.key("ok").truth(family.ok);
    data.key("error").text(family.error);
    data.key("mode").text(values::gizmo_handle_mode_name(family.mode));
    data.key("width").integer(family.width);
    data.key("height").integer(family.height);
    data.key("pivot_screen").begin_array().number(family.pivot_screen.x).number(family.pivot_screen.y).end_array();
    data.key("degenerate_count").integer(family.degenerate_count);
    data.key("candidates").begin_array();
    for (const values::GizmoHitCandidate &candidate : family.candidates) {
        data.begin_object();
        data.key("handle").text(candidate.name);
        data.key("screen_a").begin_array().number(candidate.screen_a.x).number(candidate.screen_a.y).end_array();
        data.key("screen_b").begin_array().number(candidate.screen_b.x).number(candidate.screen_b.y).end_array();
        data.key("radius").number(candidate.radius);
        data.key("degenerate").truth(candidate.degenerate);
        data.end_object();
    }
    data.end_array();
}

//   The handles over the selection, the camera the viewport lays the frame out by, and the scene camera's own gizmo: the
//   three digests are the assembly's, the picking's and the scene camera's, and cameras_matched says whether the first
//   two are one camera.
void write_the_handles_data(OperatorData data, const HandlesReading &handles) {
    const values::GizmoHandleFamilyReading &reading = handles.reading;
    const ViewCameraReading &view = handles.view;
    const CameraGizmoReading &camera = handles.camera;
    data.key("selected").integer(reading.selected);
    data.key("can_translate").integer(reading.can_translate);
    data.key("can_rotate").integer(reading.can_rotate);
    data.key("families_drawn").integer(reading.families_drawn);
    data.key("translate_drawn").truth(reading.translate_drawn);
    data.key("rotate_drawn").truth(reading.rotate_drawn);
    data.key("translate").begin_object();
    write_the_handle_family_data(data, handles.translate);
    data.end_object();
    data.key("rotate").begin_object();
    write_the_handle_family_data(data, handles.rotate);
    data.end_object();
    data.key("editor_camera").truth(view.editor_camera);
    data.key("view_attached").truth(view.view_attached);
    data.key("view_frame").integer(view.frame);
    data.key("camera_source").text(view.camera_source);
    data.key("scene_camera_source").text(view.scene_camera_source);
    data.key("pivot").begin_array().number(view.pivot.x).number(view.pivot.y).number(view.pivot.z).end_array();
    data.key("yaw").number(view.yaw);
    data.key("pitch").number(view.pitch);
    data.key("distance").number(view.distance);
    data.key("assembly_camera_sha256").text(view.assembly_camera_sha256);
    data.key("picking_camera_sha256").text(view.picking_camera_sha256);
    data.key("view_scene_camera_sha256").text(view.scene_camera_sha256);
    data.key("cameras_matched").truth(view.cameras_matched);
    data.key("camera_gizmo_selected").truth(camera.selected);
    data.key("camera_gizmo_drawn").truth(camera.drawn);
    data.key("camera_gizmo_frame").integer(camera.frame);
    data.key("camera_gizmo_ok").truth(camera.ok);
    data.key("camera_gizmo_problem").text(camera.problem);
    data.key("dragging").truth(handles.dragging);
    data.key("camera_gizmo_pixel").begin_array().number(camera.pixel.x).number(camera.pixel.y).end_array();
    data.key("camera_gizmo_radius").number(camera.radius);
    data.key("edit_digest").text(handles.edit_digest);
}

void write_the_controller_reading_data(OperatorData data, const ControllerValueReading &value) {
    data.key("has_model").truth(value.has_model);
    data.key("model").integer(static_cast<long long>(value.model));
    data.key("model_identity").text(value.model_identity);
    data.key("kind").text(value.kind);
    data.key("name").text(value.name);
    data.key("frame").integer(value.frame);
    data.key("key").truth(value.key);
    data.key("value").begin_array().number(value.value.x).number(value.value.y).number(value.value.z).end_array();
    data.key("rotation")
        .begin_array()
        .number(value.rotation.x)
        .number(value.rotation.y)
        .number(value.rotation.z)
        .number(value.rotation.w)
        .end_array();
    data.key("parent").text(value.parent);
    data.key("rest").begin_array().number(value.rest.x).number(value.rest.y).number(value.rest.z).end_array();
    data.key("shadowed").truth(value.shadowed);
    data.key("motion_empty").truth(value.motion_empty);
}

void write_the_ik_graph_data(OperatorData data, const IkGraphReading &graph) {
    data.key("has_model").truth(graph.has_model);
    data.key("model").integer(static_cast<long long>(graph.model));
    data.key("model_identity").text(graph.model_identity);
    data.key("model_name").text(graph.model_name);
    data.key("model_reference").text(graph.model_reference);
    data.key("has_graph").truth(graph.has_graph);
    data.key("constraints").integer(static_cast<long long>(graph.constraints));
    data.key("derived").integer(static_cast<long long>(graph.derived));
    data.key("generated").integer(static_cast<long long>(graph.generated));
    data.key("driven_frames").integer(static_cast<long long>(graph.driven_frames));
    data.key("source").text(graph.source);
    data.key("sha256").text(graph.sha256);
    data.key("matches_model").truth(graph.matches_model);
    data.key("mismatch").text(graph.mismatch);
}

//   What rebuilding each model cost: the rows the evaluator wrote (its own product, kept as the text it is), the column
//   line of those rows, and the batch sums. The lines that come with the rows are the evaluator's words, so they land in
//   notes.
void write_the_model_usage_data(OperatorData data, const ModelUsageReading &usage,
                                const std::vector<std::string> &notes) {
    data.key("model_usage_rows").text(usage.rows);
    data.key("columns").text(usage.columns);
    data.key("runtime_builds").integer(usage.runtime_builds);
    data.key("sampler_builds").integer(usage.sampler_builds);
    data.key("skins").integer(usage.skins);
    data.key("world_matrix_updates").integer(usage.world_matrix_updates);
    data.key("after_physics_world_matrix_updates").integer(usage.after_physics_world_matrix_updates);
    data.key("notes").begin_array();
    for (const std::string &note : notes)
        data.text(note);
    data.end_array();
}

//   The bones one frame wrote: the product on disk and the frame it holds.
void write_the_bones_data(OperatorData data, const BonesReading &bones) {
    data.key("outputs").begin_array().begin_object();
    data.key("role").text("jsonl");
    data.key("path").text(bones.path);
    data.key("bytes").integer(static_cast<long long>(bones.bytes));
    data.key("sha256").text(bones.sha256);
    data.end_object().end_array();
    data.key("frame").integer(bones.frame);
    data.key("bones").integer(static_cast<long long>(bones.bones));
    data.key("path").text(bones.path);
}

}

Answer properties_of_the_selection(const Params &, OperatorData data, const EditData &edit, const session::View &view,
                                   const session::EditStack &) {
    bind_the_assets(edit);
    const FrameIndex frame = frame_this_session_stands_on(edit, view);
    PropertiesReading reading;
    reading.pose = pose_of_one_bone(edit, view, frame, true);
    reading.computed = pose_of_one_bone(edit, view, frame, false);
    reading.morph = morph_weight_of(edit, view, frame);
    reading.camera = camera_framing_of(edit, view, frame);
    write_the_properties_data(data, reading);
    return Answer();
}

//   The pixel pair this reading lays its handles out on is the pair the call itself names: the canvas belongs to the
//   front end that asked, and this layer reaches no widget.
Answer handles_over_the_selection(const Params &params, OperatorData data, const EditData &edit,
                                  const session::View &view, const session::EditStack &) {
    Answer answer;
    std::string no_canvas;
    const ViewportSite site = canvas_a_call_names(params, "handles", &no_canvas);
    if (!no_canvas.empty()) {
        answer.refuse(no_canvas);
        return answer;
    }
    bind_the_assets(edit);
    const FrameIndex frame = frame_this_session_stands_on(edit, view);
    write_the_handles_data(data, handles_of(edit, view, frame, site));
    return answer;
}

Answer value_of_one_controller(const Params &params, OperatorData data, const EditData &edit, const session::View &view,
                               const session::EditStack &) {
    Answer answer;
    std::size_t model = 0;
    std::string refusal;
    if (!model_a_call_names(edit, view, param_named(params, "model"), param_text(params, "model"), &model, &refusal)) {
        answer.refuse("controller_value: refusing: " + refusal + "; nothing was read");
        return answer;
    }
    FrameIndex frame = frame_this_session_stands_on(edit, view);
    const std::string frame_text = param_text(params, "frame");
    if (!frame_text.empty() && frame_text != "None") {
        int asked = 0;
        const std::string problem = param_integer(params, "controller_value", "frame", &asked);
        if (!problem.empty()) {
            answer.refuse("controller_value: the frame '" + frame_text +
                          "' is not a whole number (or None for the frame this session stands on); nothing was read");
            return answer;
        }
        frame = static_cast<FrameIndex>(asked);
    }
    bind_the_assets(edit);
    const std::string name = param_text(params, "name");
    write_the_controller_reading_data(data, controller_value_of(edit, view, model, name, frame));
    return answer;
}

Answer graph_of_one_model(const Params &params, OperatorData data, const EditData &edit, const session::View &view,
                          const session::EditStack &) {
    Answer answer;
    std::size_t model = 0;
    std::string refusal;
    if (!model_a_call_names(edit, view, param_named(params, "model"), param_text(params, "model"), &model, &refusal)) {
        answer.refuse("ik_graph: refusing: " + refusal + "; nothing was read");
        return answer;
    }
    bind_the_assets(edit);
    IkGraphReading reading;
    reading.has_model = true;
    reading.model = model;
    reading.model_identity = model_identity_cell(edit, model);
    reading.model_reference = model_reference(edit, model);
    const ModelAsset *asset = asset_of(edit, model);
    reading.model_name = asset != nullptr ? asset->name : std::string();
    const ModelValue *held = edit.model_at(model);
    const GraphCell cell = constraint_graph_of(edit, model);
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
    write_the_ik_graph_data(data, reading);
    return answer;
}

Answer cost_of_each_model(const Params &, OperatorData data, const EditData &edit, const session::View &view,
                          const session::EditStack &) {
    bind_the_assets(edit);
    const FrameIndex frame = frame_this_session_stands_on(edit, view);
    std::vector<std::string> notes;
    write_the_model_usage_data(data, model_usage_of(edit, view, frame, &notes), notes);
    return Answer();
}

Answer bones_of_one_frame(const Params &params, OperatorData data, const EditData &edit, const session::View &view,
                          const session::EditStack &) {
    Answer answer;
    bind_the_assets(edit);
    const BonesReading reading =
        bones_of(edit, view, param_text(params, "output"), param_text(params, "model"), param_text(params, "format"));
    if (!reading.ok) {
        answer.refuse("dump_bones: " + reading.problem);
        return answer;
    }
    write_the_bones_data(data, reading);
    return answer;
}

//   The face and the purity are read off the implementations, never written in a declaration: these lines are what
//   proves it. Every one of the six reads the three values and writes none of them.
static_assert(writes_of_the_implementation<decltype(&properties_of_the_selection)>.empty());
static_assert(writes_of_the_implementation<decltype(&handles_over_the_selection)>.empty());
static_assert(writes_of_the_implementation<decltype(&value_of_one_controller)>.empty());
static_assert(writes_of_the_implementation<decltype(&graph_of_one_model)>.empty());
static_assert(writes_of_the_implementation<decltype(&cost_of_each_model)>.empty());
static_assert(writes_of_the_implementation<decltype(&bones_of_one_frame)>.empty());
static_assert(!touches_the_state_of_the_implementation<decltype(&properties_of_the_selection)>);
static_assert(!touches_the_state_of_the_implementation<decltype(&handles_over_the_selection)>);
static_assert(!touches_the_state_of_the_implementation<decltype(&value_of_one_controller)>);
static_assert(!touches_the_state_of_the_implementation<decltype(&graph_of_one_model)>);
static_assert(!touches_the_state_of_the_implementation<decltype(&cost_of_each_model)>);
static_assert(!touches_the_state_of_the_implementation<decltype(&bones_of_one_frame)>);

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
    Operator properties = a_rig_reading("properties", OperatorVisibility::Internal, properties_of_the_selection);
    properties.summary =
        "the numbers the properties panel shows for the selection at this frame, read now: the selected bone's seven"
        " cells (as they stand, and only if this frame has been computed), the selected morph's weight, and the scene"
        " camera's framing. Reading them assembles nothing: a frame that has not been computed says so instead";
    properties.declares_the_data = [](io::DataSink &sink) {
        OperatorData data(sink);
        write_the_properties_data(data, PropertiesReading{});
    };
    add_operator(properties);

    Operator handles = a_rig_reading("handles", OperatorVisibility::Internal, handles_over_the_selection);
    handles.summary =
        "the handles drawn over the selection at this frame, read now: which families are drawn, the screen-space"
        " geometry of each family (its pivot, every candidate's two points and radius, and whether it is degenerate),"
        " the camera gizmo drawn over the scene camera, and the camera this viewport lays the frame out by. It reads"
        " the pixel pair the call itself names (the window reads it off its own viewport widget, a script declares its"
        " own), and writes nothing";
    handles.params = {OperatorParam{"width", false, width_parameter_summary(), "", ParamType::Integer, false},
                      OperatorParam{"height", false, height_parameter_summary(), "", ParamType::Integer, false}};
    handles.declares_the_data = [](io::DataSink &sink) {
        OperatorData data(sink);
        write_the_handles_data(data, HandlesReading{});
    };
    add_operator(handles);

    Operator controller_value = a_rig_reading("controller_value", OperatorVisibility::Visible, value_of_one_controller);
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
    controller_value.declares_the_data = [](io::DataSink &sink) {
        OperatorData data(sink);
        write_the_controller_reading_data(data, ControllerValueReading{});
    };
    add_operator(controller_value);

    Operator ik_graph = a_rig_reading("ik_graph", OperatorVisibility::Visible, graph_of_one_model);
    ik_graph.summary =
        "the constraint graph the model this call names stands on, read now: how many constraints it has, how many of"
        " them came from the model's own PMX IK, how many were generated from controllers, how many frames this motion"
        " drives through one of the graph's controllers, and where the graph came from (none / model / project / file /"
        " controller)";
    ik_graph.params = {OperatorParam{"model", false, kTheModelThisCallNames, "", ParamType::Text}};
    ik_graph.declares_the_data = [](io::DataSink &sink) {
        OperatorData data(sink);
        write_the_ik_graph_data(data, IkGraphReading{});
    };
    add_operator(ik_graph);

    Operator model_usage = a_rig_reading("model_usage", OperatorVisibility::Visible, cost_of_each_model);
    model_usage.summary =
        "what rebuilding each model of this scene cost so far, read now: the state it was built with and the sampler"
        " bound to its motion, one row per model in scene order, with the two batch sums of those rows. The rows are"
        " the evaluator's own account, and the skin path's count is not one of them";
    model_usage.declares_the_data = [](io::DataSink &sink) {
        OperatorData data(sink);
        write_the_model_usage_data(data, ModelUsageReading{}, std::vector<std::string>{});
        write_the_model_usage_data(data, ModelUsageReading{}, std::vector<std::string>{std::string()});
    };
    add_operator(model_usage);

    Operator dump_bones = a_rig_reading("dump_bones", OperatorVisibility::Visible, bones_of_one_frame);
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
    dump_bones.declares_the_data = [](io::DataSink &sink) {
        OperatorData data(sink);
        write_the_bones_data(data, BonesReading{});
    };
    add_operator(dump_bones);
}

}
}
