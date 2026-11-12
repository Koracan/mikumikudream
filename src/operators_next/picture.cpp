#include "operators_next/picture.h"

#include "core/camera.h"
#include "core/editor_camera.h"
#include "core/log_line.h"
#include "cpu_render/png_writer.h"
#include "cpu_render/raster.h"
#include "cpu_render/vertex_format.h"
#include "eval/skeleton_evaluator.h"
#include "eval/skinning.h"
#include "io/json_writer.h"
#include "operators_next/answer.h"
#include "operators_next/derived_store.h"
#include "operators_next/operator.h"
#include "operators_next/registry.h"
#include "operators_next/values.h"
#include "operators_next/world.h"
#include "report/manifest.h"
#include "session/bone_overlay.h"
#include "session/screenshot_limits.h"
#include "session_next/selection.h"
#include "session/the_answer.h"
#include "session_next/view_write.h"

#include <cstddef>
#include <cstdint>
#include <filesystem>
#include <string>
#include <system_error>
#include <utility>
#include <vector>

namespace mmdm {
namespace operators {

namespace {

//   The scene camera's framing at one frame, with the candidate a gesture holds laid over the track: the picture and
//   the pick are laid out by the same camera the handles reading and the assembly use, so the frame that is drawn and
//   the frame that is picked cannot part company over a camera gesture in flight.
session::SceneCamera the_scene_camera_at(const EditData &edit, const session::View &view, FrameIndex frame) {
    if (const GestureOverrideCamera *candidate = view.candidate().camera_at();
        candidate != nullptr && candidate->camera.frame == frame)
        return session::SceneCamera{candidate->camera, false, "candidate"};
    return session::scene_camera_at(edit.camera_keys(), edit.camera_source(), frame);
}

//   The camera this viewport looks through: the scene camera while the view is attached to it or while the editor
//   camera is not the one in use, the editor camera otherwise.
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

//   The bones the frame's picture is drawn from: the store's own evaluation of that frame, which is asked for at the
//   export rule's world - walked from the start frame with the pre-roll on - whatever the view's preview cell says. A
//   picture that changed with the road the world happened to arrive by is not the value's picture, and this is the one
//   cell that can make it one. No bone is evaluated here.
const std::vector<ModelEvaluation> &the_pose_the_picture_stands_on(const EditData &edit, const session::View &view,
                                                                   FrameIndex frame) {
    const session::View the_export_rule = session::write_the_preview(view, session::kPreviewExport);
    the_world_stands_on_the_frame(edit, the_export_rule, frame);
    return the_derived_store().the_pose_at(edit, the_export_rule, frame);
}

//   What one pick answers: the pixel it was asked about, the model it is about, and the handle that pixel is under - or
//   that nothing is. The depth is the camera-space depth of the marker that won, read off the winning candidate, so the
//   number this answer prints is the number the choice was made on.
struct PickReading {
    int frame = -1;
    int width = 0;
    int height = 0;
    double x = 0.0;
    double y = 0.0;
    int model = -1;
    std::string model_identity;
    std::string model_name;
    std::string camera_source;
    bool hit = false;
    std::string handle;
    std::string shape;
    int bone = -1;
    std::string bone_name;
    std::string controller;
    double t = -1.0;
    double depth = 0.0;
    double pixel_distance = 0.0;
    double marker_reach = 0.0;
    std::size_t candidates = 0;
    std::size_t hits = 0;
    std::string problem;
};

std::string the_pick_text(const PickReading &reading) {
    std::string text = "{\"frame\":" + json::integer(reading.frame);
    text += ",\"pixel\":{\"x\":" + json::number(reading.x) + ",\"y\":" + json::number(reading.y) + "}";
    text += ",\"viewport\":{\"width\":" + json::integer(reading.width) +
            ",\"height\":" + json::integer(reading.height) + "}";
    text += ",\"model_index\":" + json::integer(reading.model);
    text += ",\"model_identity\":" + json::quote(reading.model_identity);
    text += ",\"model_name\":" + json::quote(reading.model_name);
    text += ",\"hit\":" + std::string(reading.hit ? "true" : "false");
    text += ",\"handle\":" + json::quote(reading.handle);
    text += ",\"shape\":" + json::quote(reading.shape);
    text += ",\"bone\":" + json::integer(reading.bone);
    text += ",\"bone_name\":" + json::quote(reading.bone_name);
    text += ",\"controller\":" + json::quote(reading.controller);
    text += ",\"t\":" + (reading.t >= 0.0 ? json::number(reading.t) : std::string("null"));
    text += ",\"depth\":" + json::number(reading.depth);
    text += ",\"pixel_distance\":" + json::number(reading.pixel_distance);
    text += ",\"marker_reach\":" + json::number(reading.marker_reach);
    text += ",\"candidates\":" + json::integer(static_cast<long long>(reading.candidates));
    text += ",\"hits\":" + json::integer(static_cast<long long>(reading.hits));
    text += ",\"camera_source\":" + json::quote(reading.camera_source);
    text += ",\"problem\":" + json::quote(reading.problem) + "}";
    return text;
}

//   The candidate the decision came out of: the same bone (or the same controller) and a marker the pixel is inside,
//   which is the only row decide_pick_core can have taken.
const session::PickCandidate *the_candidate_that_won(const session::PickResult &pick) {
    for (const session::PickCandidate &candidate : pick.candidates) {
        if (!candidate.pickable || !candidate.inside)
            continue;
        if (candidate.bone == pick.decision.bone && candidate.controller == pick.decision.controller)
            return &candidate;
    }
    return nullptr;
}

std::string the_pixel_pair(int width, int height) { return std::to_string(width) + "x" + std::to_string(height); }

//   The pixel pair and the two numbers this reading is asked for are cells of the call: a reading writes nothing, so it
//   cannot be the one that records where the pointer is or how big the canvas is.
std::string the_pick_the_call_names(const Params &params) {
    int width = 0;
    int height = 0;
    if (const std::string bad = param_integer(params, "pick", "width", &width); !bad.empty())
        return bad;
    if (const std::string bad = param_integer(params, "pick", "height", &height); !bad.empty())
        return bad;
    if (width <= 0 || height <= 0)
        return "pick: refusing: the pixels used for picking are " + the_pixel_pair(width, height) +
               " (both width and height must be > 0) - without a pixel pair there is no screen geometry; nothing was"
               " read";
    return {};
}

//   The path and the device are cells of the call, so they are judged before the implementation runs. The size is not
//   a cell of the call: a picture is drawn at the size of the viewport the view carries, and that is judged where the
//   view is.
std::string the_frame_the_call_names(const Params &params) {
    if (param_text(params, "output").empty())
        return "render_frame: refusing: it has to name --output: a picture that is written nowhere is not a picture;"
               " nothing was drawn";
    const std::string device = param_text(params, "device");
    if (!device.empty() && device != cpu_render::kCpuRendererName)
        return "render_frame cannot draw with '" + device +
               "': this layer draws with the cpu raster and holds no graphics device, so it has no renderer named '" +
               device + "' (it draws with '" + std::string(cpu_render::kCpuRendererName) + "'); nothing was done";
    return {};
}

//   The size this run draws at, read off the viewport site the view carries: a picture is one frame of one canvas, and
//   the canvas' two sides are a cell of the value the viewport was last told about - never a second copy in this call.
std::string the_canvas_this_view_carries(const session::View &view, int *width, int *height) {
    *width = view.gesture().site.width;
    *height = view.gesture().site.height;
    if (*width <= 0 || *height <= 0)
        return "render_frame: refusing: the pixels this run draws on are " + the_pixel_pair(*width, *height) +
               " (both width and height must be > 0) - a picture is drawn at the size of the viewport the view"
               " carries, and this view carries none; nothing was drawn";
    if (*width > session::kMaxScreenshotSide || *height > session::kMaxScreenshotSide)
        return "render_frame: refusing: no side of a picture is longer than " +
               std::to_string(session::kMaxScreenshotSide) + " pixels, and this view carries " +
               the_pixel_pair(*width, *height) + "; nothing was drawn";
    return {};
}

Answer the_pick_under_a_pixel(const Params &params, const EditData &edit, const session::View &view,
                              const session::EditStack &) {
    Answer answer;
    answer.reading.shape = AnswerShape::Text;
    PickReading reading;
    (void)param_integer(params, "pick", "width", &reading.width);
    (void)param_integer(params, "pick", "height", &reading.height);
    (void)param_number(params, "pick", "x", &reading.x);
    (void)param_number(params, "pick", "y", &reading.y);
    const std::string the_model_named = param_text(params, "model");
    std::size_t model = 0;
    std::string refusal;
    if (!the_model_a_call_names(edit, view, param_named(params, "model"), the_model_named, &model, &refusal)) {
        answer.reading.text = the_pick_text(reading);
        answer.refuse("pick: refusing: " + refusal + "; nothing was read");
        return answer;
    }
    reading.model = static_cast<int>(model);
    reading.model_identity = the_model_identity_cell(edit, model);
    bind_the_assets(edit);
    const ModelAsset *asset = the_asset_of(edit, model);
    const MotionValue *motion = edit.motion_of(model);
    if (asset == nullptr || motion == nullptr) {
        answer.reading.text = the_pick_text(reading);
        answer.refuse("pick: refusing: the model this call names (" + reading.model_identity +
                      ") names no file this session parsed, so there is no skeleton a pixel could be put under;"
                      " nothing was read");
        return answer;
    }
    reading.model_name = asset->name;
    const FrameIndex frame = the_frame_this_session_stands_on(edit, view);
    reading.frame = static_cast<int>(frame);
    const std::vector<ModelEvaluation> &poses = the_pose_the_picture_stands_on(edit, view, frame);
    if (model >= poses.size() || poses[model].bones.size() != asset->skeleton.bones.size()) {
        answer.reading.text = the_pick_text(reading);
        answer.refuse("pick: refusing: the pose this frame answers does not line up with the skeleton of " +
                      the_model_cell(edit, asset, model) + " (" +
                      std::to_string(model < poses.size() ? poses[model].bones.size() : 0) + " bone(s) against " +
                      std::to_string(asset->skeleton.bones.size()) +
                      "): a misaligned pose is worse than no pick at all; nothing was read");
        return answer;
    }
    const session::SceneCamera camera = the_camera_the_viewport_looks_through(edit, view, frame);
    reading.camera_source = camera.source;
    const session::PickResult pick =
        session::pick_bone(model, *asset, *motion, poses[model], camera.camera, reading.width, reading.height,
                           static_cast<float>(reading.x), static_cast<float>(reading.y), frame, view.candidate());
    if (!pick.ok) {
        reading.problem = pick.error;
        answer.reading.text = the_pick_text(reading);
        answer.refuse("pick: refusing: " + pick.error);
        return answer;
    }
    reading.candidates = pick.pickable_count;
    reading.hits = pick.hit_count;
    //   The camera gizmo's gaze dot is judged first, as the gizmo's own press judges it: it is drawn over the frame and
    //   a pixel it holds is the camera's and not a bone's.
    const session::SceneCamera scene = the_scene_camera_at(edit, view, frame);
    const session::CameraGazePick gaze =
        session::pick_the_camera_gaze(camera.camera, scene.camera.look_at, reading.width, reading.height,
                                      static_cast<float>(reading.x), static_cast<float>(reading.y));
    const bool the_gizmo_is_drawn =
        session::the_camera_gizmo_is_drawn(view.editor_camera(), view.attached(), view.overlay());
    if (gaze.inside && the_gizmo_is_drawn) {
        const CameraViewProjection matrices = camera_view_projection(
            camera.camera, static_cast<float>(reading.width) / static_cast<float>(reading.height));
        reading.hit = true;
        reading.handle = "camera-gaze";
        reading.shape = "gaze-dot";
        reading.pixel_distance = gaze.pixel_distance;
        reading.marker_reach = gaze.radius;
        reading.depth = mat4_transform_point(matrices.view, scene.camera.look_at).z;
    } else if (const session::PickCandidate *won = the_candidate_that_won(pick); won != nullptr) {
        reading.hit = true;
        reading.handle = "marker";
        reading.shape = session::marker_shape_name(won->shape);
        reading.bone = won->bone;
        reading.bone_name = won->controller.empty() ? won->name : std::string();
        reading.controller = won->controller;
        reading.t = won->t;
        reading.depth = won->depth;
        reading.pixel_distance = won->pixel_distance;
        reading.marker_reach = won->marker_reach;
    }
    answer.reading.text = the_pick_text(reading);
    const std::string line =
        std::string("pick: pixel (") + json::number(reading.x) + ", " + json::number(reading.y) + ") of a " +
        the_pixel_pair(reading.width, reading.height) + " viewport on frame " + std::to_string(reading.frame) + " of " +
        the_model_cell(edit, asset, model) +
        (reading.hit ? (std::string(": the ") +
                        (reading.controller.empty() ? ("bone '" + reading.bone_name + "'")
                                                    : ("controller '" + reading.controller + "'")) +
                        " holds it (" + reading.shape + ", depth " + json::number(reading.depth) + ", " +
                        std::to_string(reading.hits) + " marker(s) under the pixel of " +
                        std::to_string(reading.candidates) + " that can be picked)")
                     : std::string(": no marker holds this pixel (") + std::to_string(reading.candidates) +
                           " can be picked, none of them under it) - an empty pixel is an answer and not a"
                           " failure") +
        "; this is a reading: it wrote no cell and moved no selection";
    answer.log.assign(1, log_line(LogLevel::Ok, line));
    return answer;
}

Answer the_frame_drawn_to_a_file(const Params &params, const EditData &edit, const session::View &view,
                                 const session::EditStack &) {
    Answer answer;
    answer.reading.shape = AnswerShape::Text;
    const std::string path = param_text(params, "output");
    int width = 0;
    int height = 0;
    if (const std::string why = the_canvas_this_view_carries(view, &width, &height); !why.empty()) {
        answer.refuse(why);
        answer.reading.text = answer.refusal;
        return answer;
    }
    bind_the_assets(edit);
    const FrameIndex frame = the_frame_this_session_stands_on(edit, view);
    const std::vector<ModelEvaluation> &poses = the_pose_the_picture_stands_on(edit, view, frame);
    if (poses.size() < edit.models()) {
        answer.refuse("render_frame: refusing: the pose this frame answers carries " + std::to_string(poses.size()) +
                      " model row(s) and this scene holds " + std::to_string(edit.models()) +
                      ": refuse to draw a picture that would be missing an instance; nothing was drawn");
        answer.reading.text = answer.refusal;
        return answer;
    }
    //   The still half of each instance (the rest mesh), the beat half (its bone matrices and morph weights) and the
    //   index stream the triangles are read by. They are built per call and outlive the draw: the renderer only borrows
    //   them.
    std::vector<SkinMesh> meshes(edit.models());
    std::vector<std::vector<Mat4>> bone_matrices(edit.models());
    std::vector<cpu_render::RenderInstanceView> instances(edit.models());
    for (std::size_t model = 0; model < edit.models(); model++) {
        const ModelAsset *asset = the_asset_of(edit, model);
        if (asset == nullptr) {
            answer.refuse("render_frame: refusing: the model at position " + std::to_string(model) + " (" +
                          the_model_identity_cell(edit, model) +
                          ") names no file this session parsed, so there is no mesh to draw; nothing was drawn");
            answer.reading.text = answer.refusal;
            return answer;
        }
        build_skin_mesh(*asset, &meshes[model]);
        bone_matrix_stream(*asset, poses[model].bones, &bone_matrices[model]);
        cpu_render::RenderInstanceView &instance = instances[model];
        instance.vertex_count = meshes[model].rest.size() / static_cast<std::size_t>(cpu_render::kViewportVertexFloats);
        instance.vertices = meshes[model].rest.data();
        instance.skin_attributes = meshes[model].attributes.empty() ? nullptr : meshes[model].attributes.data();
        instance.morph_hits = meshes[model].morph_hits.empty() ? nullptr : meshes[model].morph_hits.data();
        instance.morph_hit_count = meshes[model].morph_hit_count();
        instance.bone_matrices = bone_matrices[model].empty() ? nullptr : bone_matrices[model].data();
        instance.bone_count = bone_matrices[model].empty() ? 0 : bone_matrices[model].size() - 1;
        instance.morph_weights = poses[model].morph_weights.empty() ? nullptr : poses[model].morph_weights.data();
        instance.morph_weight_count = poses[model].morph_weights.size();
        instance.indices = asset->indices.empty() ? nullptr : asset->indices.data();
        instance.index_count = asset->indices.size();
        instance.model_path = asset->key.path.c_str();
    }
    const session::SceneCamera camera = the_camera_the_viewport_looks_through(edit, view, frame);
    const float aspect = static_cast<float>(width) / static_cast<float>(height);
    const CameraViewProjection matrices = camera_view_projection(camera.camera, aspect);
    cpu_render::RenderRequest request;
    request.width = width;
    request.height = height;
    request.view = matrices.view;
    request.projection = matrices.projection;
    request.eye = camera.camera.eye;
    request.instances = instances;
    request.display = view.display();
    const cpu_render::RenderImage image = cpu_render::raster_the_frame(request);
    if (!image.ok) {
        answer.refuse("render_frame: refusing: the picture was not drawn:" +
                      (image.problem.empty() ? std::string(" the renderer drew nothing") : image.problem));
        answer.reading.text = answer.refusal;
        return answer;
    }
    std::string problem;
    if (!cpu_render::write_png_rgb8(path, image.width, image.height, image.rgba8, &problem)) {
        answer.refuse("render_frame: refusing: the picture was drawn and not written:" + problem +
                      "; nothing was written to disk");
        answer.reading.text = answer.refusal;
        return answer;
    }
    std::error_code error;
    const std::uintmax_t bytes = std::filesystem::file_size(std::filesystem::u8path(path), error);
    const std::string sha256 = sha256_file(path, &problem);
    if (error || sha256.empty()) {
        answer.refuse("render_frame: refusing: the picture on disk cannot be read back (" + session::quote(path) +
                      ": " + (error ? error.message() : problem) + ")");
        answer.reading.text = answer.refusal;
        return answer;
    }
    answer.outputs.push_back(OperatorOutput{"png", path, static_cast<long long>(bytes), sha256});
    const std::string line =
        "render_frame: path=" + session::quote(path) + " bytes=" + std::to_string(bytes) + " sha256=" + sha256 +
        " width=" + std::to_string(image.width) + " height=" + std::to_string(image.height) +
        " frame=" + std::to_string(frame) + " models=" + std::to_string(edit.models()) + " camera=" + camera.source +
        " renderer=" + std::string(cpu_render::kCpuRendererName) +
        "; a picture is a product on disk and not a cell: this call wrote none of the three values";
    answer.reading.text = line;
    answer.log.assign(1, log_line(LogLevel::Ok, line));
    return answer;
}

//   The face and the purity are read off the implementations, never written in a declaration: these lines are what
//   proves it. Both of them read the three values and write none of them, and neither is handed the state.
static_assert(writes_of_the_implementation<decltype(&the_pick_under_a_pixel)>.empty());
static_assert(writes_of_the_implementation<decltype(&the_frame_drawn_to_a_file)>.empty());
static_assert(!touches_the_state_of_the_implementation<decltype(&the_pick_under_a_pixel)>);
static_assert(!touches_the_state_of_the_implementation<decltype(&the_frame_drawn_to_a_file)>);

template <class Implementation>
Operator a_picture_operator(const char *name, OperatorVisibility visibility, Implementation run) {
    Operator op{name, visibility};
    op.set_the_implementation(run);
    return op;
}

}

void register_the_picture_family() {
    Operator pick = a_picture_operator("pick", OperatorVisibility::Visible, the_pick_under_a_pixel);
    pick.summary =
        "what one viewport pixel has under it, read now: the handle that holds the pixel (a bone marker - a circle for a"
        " bone that cannot translate and a square for one that can - a controller's marker, or the scene camera's gaze"
        " dot), the bone or controller it belongs to, the camera-space depth the choice was made on, how far the pixel"
        " is from that marker's centre, and how many markers this model puts under it at all. It picks the markers the"
        " overlay draws and nothing else: a pixel that holds no marker is answered as empty, which is not a failure;"
        " pick(x, y, width, height, model)";
    pick.params = {
        OperatorParam{"x", true,
                      "the x coordinate of the viewport pixel to ask about, in the viewport widget's own pixels (origin"
                      " at the top left, the same pair the click itself reports)",
                      "", ParamType::Number},
        OperatorParam{"y", true,
                      "the y coordinate of the viewport pixel to ask about, in the viewport widget's own pixels"
                      " (origin at the top left, y downwards)",
                      "", ParamType::Number},
        OperatorParam{"width", true, "the viewport's width in real widget pixels", "", ParamType::Integer},
        OperatorParam{"height", true, "the viewport's height in real widget pixels", "", ParamType::Integer},
        OperatorParam{"model", false,
                      "which model this call is about, by the identity the readings report (#3); left out (or None)"
                      " means the model the selection stands on. A position is not an identity, and a name no model of"
                      " this scene carries is refused by name",
                      "", ParamType::Text}};
    pick.rules_of_the_call = the_pick_the_call_names;
    add_operator(pick);

    Operator frame = a_picture_operator("render_frame", OperatorVisibility::Visible, the_frame_drawn_to_a_file);
    frame.summary =
        "draw the frame this session stands on into a PNG with the camera this viewport looks through and the display"
        " switches this view already holds, and move nothing; the answer names the file it wrote:"
        " render_frame(output, device). The picture is drawn at the size of the viewport this view carries, and its"
        " bones are the store's own evaluation of that frame at the export rule's world, so the same value at the same"
        " frame draws the same bytes however the world got there. The picture is a product on disk: this call writes no"
        " cell of the three values and counts as no step of the undo history";
    frame.params = {
        OperatorParam{"output", true, "where the PNG is written (an empty path writes nothing)", "", ParamType::Text},
        OperatorParam{
            "device", false,
            "the renderer this run draws with, one of the values cell (cpu or gpu); without it this run draws"
            " with the cpu raster, which is the one renderer this layer holds, and an override changes nothing"
            " outside this one run",
            std::string(std::string(cpu_render::kCpuRendererName) + "," + cpu_render::kGpuRendererName),
            ParamType::Text}};
    frame.rules_of_the_call = the_frame_the_call_names;
    add_operator(frame);
}

}
}
