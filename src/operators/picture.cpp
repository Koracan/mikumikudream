#include "operators/picture.h"

#include "core/camera.h"
#include "core/log_line.h"
#include "core/path_text.h"
#include "cpu_render/png_writer.h"
#include "cpu_render/renderer_registry.h"
#include "cpu_render/vertex_format.h"
#include "io/json_writer.h"
#include "operators/answer.h"
#include "operators/derived_store.h"
#include "operators/operator.h"
#include "operators/registry.h"
#include "operators/values.h"
#include "operators/viewport_scene.h"
#include "operators/world.h"
#include "eval/skeleton_evaluator.h"
#include "report/manifest.h"
#include "session/bone_overlay.h"
#include "operators/screenshot_limits.h"
#include "session/selection.h"
#include "io/text_spelling.h"
#include "session/view_write.h"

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

//   The path is a cell of the call, so it is judged before the implementation runs. The device is not: whether this
//   build carries that renderer is the renderer table's answer, and that is asked of the table itself.
std::string the_frame_the_call_names(const Params &params) {
    if (param_text(params, "output").empty())
        return "render_frame: refusing: it has to name --output: a picture that is written nowhere is not a picture;"
               " nothing was drawn";
    return {};
}

//   The device this call names: without one this run draws with the cpu raster. A name is not checked here - the table
//   below is the one place that answers whether this build carries it.
std::string the_device_this_call_names(const Params &params) {
    const std::string named = param_text(params, "device");
    return named.empty() ? std::string(cpu_render::kCpuRendererName) : named;
}

//   The names that may be written in a call's device cell: the renderer table this build carries, in the order a caller
//   may name them. A build that links no graphics layer has no gpu cell, so its device cell declares one value less.
std::string the_renderers_this_build_carries() {
    std::string names;
    for (const std::string &one : cpu_render::RendererRegistry::instance().names()) {
        if (!names.empty())
            names += ",";
        names += one;
    }
    return names;
}

//   The batch this picture is drawn from: the same assembly the viewport draws, so both renderers get one geometry, one
//   material section and one overlay fact set, and neither of them is built a second time here.
std::string the_batch_of_this_picture(const EditData &edit, const session::View &view, int width, int height,
                                      session::ViewportScene *scene) {
    session::SessionSceneRequest request;
    request.width = width;
    request.height = height;
    //   渲染帧那一条永远点名那个世界的走法：同一份值同一帧画出同一批字节。
    request.world_start = values::WorldStartPoint::StartFrame;
    request.overlay = view.overlay();
    const std::size_t selected = the_index_of_the_model(edit, view.selection().model_identity);
    request.selected_model = selected < edit.models() ? selected : 0;
    view.selection().bones.for_each([&](const BoneIndex bone) { request.selected_bones.push_back(bone); });
    request.selected_controller = view.selection().controller;
    request.main_bone = view.selection().main_bone();
    request.camera_selected = view.selection().on_the_scene_camera;
    *scene = session::assemble_viewport_scene(request, edit, view);
    if (!scene->ok)
        return "render_frame: refusing: the batch this picture is drawn from was not assembled: " + scene->error;
    return {};
}

//   The request the renderer table's entry is handed: both halves of every instance are borrowed from that batch, and
//   the texture tables outlive the draw because a renderer reads them through a pointer.
cpu_render::RenderRequest the_request_of(const session::ViewportScene &scene, int width, int height,
                                         const cpu_render::DisplayOptions &display,
                                         std::vector<std::vector<const char *>> *texture_tables) {
    cpu_render::RenderRequest request;
    request.width = width;
    request.height = height;
    request.view = scene.matrices.view;
    request.projection = scene.matrices.projection;
    request.eye = scene.camera.eye;
    request.display = display;
    request.bone_overlay = &scene.bone_overlay;
    texture_tables->clear();
    texture_tables->resize(scene.instances.size());
    request.instances.reserve(scene.instances.size());
    for (std::size_t at = 0; at < scene.instances.size(); at++) {
        const session::ViewportInstanceData &given = scene.instances[at];
        const session::AssetGeometry *geometry = given.still.geometry.get();
        cpu_render::RenderInstanceView instance;
        instance.vertices = given.still.vertices.data();
        instance.vertex_count = given.still.vertices.size() / cpu_render::kViewportVertexFloats;
        instance.skin_attributes =
            geometry != nullptr && !geometry->still.attributes.empty() ? geometry->still.attributes.data() : nullptr;
        instance.morph_hits =
            geometry != nullptr && !geometry->still.morph_hits.empty() ? geometry->still.morph_hits.data() : nullptr;
        instance.morph_hit_count = geometry != nullptr ? geometry->still.morph_hit_count() : 0;
        instance.bone_matrices = given.beat.bone_matrices.empty() ? nullptr : given.beat.bone_matrices.data();
        instance.bone_count = given.beat.bone_matrices.empty() ? 0 : given.beat.bone_matrices.size() - 1;
        instance.morph_weights = given.beat.morph_weights.empty() ? nullptr : given.beat.morph_weights.data();
        instance.morph_weight_count = given.beat.morph_weights.size();
        instance.bone_stream_version = given.beat.version.c_str();
        instance.indices = given.still.indices.data();
        instance.index_count = given.still.indices.size();
        instance.materials = given.still.materials.data();
        instance.material_count = given.still.materials.size();
        instance.asset_geometry_id = geometry != nullptr ? geometry->id : 0;
        for (const std::string &texture : given.textures)
            (*texture_tables)[at].push_back(texture.c_str());
        instance.textures = (*texture_tables)[at].data();
        instance.texture_count = (*texture_tables)[at].size();
        instance.model_path = given.model_path.c_str();
        request.instances.push_back(instance);
    }
    return request;
}

//   The line the answer prints: the file, the pixels, which renderer drew them, which device it came up on, and what
//   this run built to draw them. The device cells are the drawn frame's own; the renderer names the table's entry.
std::string the_frame_line(const session::ViewportScene &scene, const cpu_render::RenderRequest &request,
                           const cpu_render::RenderImage &image, const cpu_render::Renderer &renderer,
                           const std::string &path, std::uintmax_t bytes, const std::string &sha256) {
    const std::string backend = image.backend.empty() ? renderer.backend : image.backend;
    const std::string adapter = image.adapter.empty() ? renderer.adapter : image.adapter;
    const cpu_render::RenderFacts &facts = image.facts;
    return "render_frame: path=" + io::quote(path) + " bytes=" + std::to_string(bytes) + " sha256=" + sha256 +
           " width=" + std::to_string(image.width) + " height=" + std::to_string(image.height) +
           " frame=" + std::to_string(scene.frame) + " models=" + std::to_string(request.instances.size()) +
           " camera=" + scene.camera_source + " renderer=" + renderer.name + " backend=" + backend +
           " adapter=" + io::quote(adapter) + " devices=" + std::to_string(facts.devices) +
           " targets=" + std::to_string(facts.targets) + " pipelines=" + std::to_string(facts.pipelines) +
           " static_geometry_uploads=" + std::to_string(facts.static_geometry_uploads) +
           " bone_overlay_beats=" + std::to_string(facts.bone_overlay_beats) +
           " bone_overlay_rebuilds=" + std::to_string(facts.bone_overlay_rebuilds) +
           " bone_overlay_capacity_bytes=" + std::to_string(facts.bone_overlay_capacity_bytes) +
           "; a picture is a product on disk and not a cell: this call wrote none of the three values";
}

Answer the_pick_under_a_pixel(const Params &params, const EditData &edit, const session::View &view,
                              const session::EditStack &) {
    Answer answer;
    answer.reading.shape = AnswerShape::Text;
    PickReading reading;
    std::string no_canvas;
    const ViewportSite canvas = the_canvas_a_call_names(params, "pick", &no_canvas);
    if (!no_canvas.empty()) {
        answer.reading.text = the_pick_text(reading);
        answer.refuse(no_canvas);
        return answer;
    }
    reading.width = canvas.width;
    reading.height = canvas.height;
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
    const values::SceneCamera camera = the_camera_the_viewport_looks_through(edit, view, frame);
    reading.camera_source = camera.source;
    //   A candidate pose names its model by the number the document gives it, so the pick is asked by that number.
    const ModelValue *held = edit.model_at(model);
    const session::PickResult pick = session::pick_bone(
        held == nullptr ? 0 : held->model_identity(), *asset, *motion, poses[model], camera.camera, reading.width,
        reading.height, static_cast<float>(reading.x), static_cast<float>(reading.y), frame, view.candidate());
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
    const values::SceneCamera scene = the_scene_camera_at(edit, view, frame);
    const session::CameraGazePick gaze =
        session::pick_the_camera_gaze(camera.camera, scene.camera.look_at, reading.width, reading.height,
                                      static_cast<float>(reading.x), static_cast<float>(reading.y));
    const bool the_gizmo_is_drawn =
        values::the_camera_gizmo_is_drawn(view.editor_camera(), view.attached(), view.overlay());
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
        reading.shape = values::marker_shape_name(won->shape);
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
    const std::string device = the_device_this_call_names(params);
    //   表里没有那一格就是具名拒绝：这一版没有它，就说没有它，不悄悄退回 cpu。
    const cpu_render::RendererRegistry &table = cpu_render::RendererRegistry::instance();
    if (const std::string why = table.why_not_available(device); !why.empty()) {
        answer.refuse("render_frame cannot draw with '" + device + "': " + why + "; nothing was done");
        answer.reading.text = answer.refusal;
        return answer;
    }
    const cpu_render::Renderer *renderer = table.find(device);
    std::string no_canvas;
    const ViewportSite canvas = the_canvas_a_call_names(params, "render_frame", &no_canvas);
    if (!no_canvas.empty()) {
        answer.refuse(no_canvas);
        answer.reading.text = answer.refusal;
        return answer;
    }
    const int width = canvas.width;
    const int height = canvas.height;
    if (width > values::kMaxScreenshotSide || height > values::kMaxScreenshotSide) {
        answer.refuse("render_frame: refusing: no side of a picture is longer than " +
                      std::to_string(values::kMaxScreenshotSide) + " pixels, and this call stands on " +
                      the_pixel_pair(width, height) + "; nothing was drawn");
        answer.reading.text = answer.refusal;
        return answer;
    }
    session::ViewportScene scene;
    if (const std::string why = the_batch_of_this_picture(edit, view, width, height, &scene); !why.empty()) {
        answer.refuse(why);
        answer.reading.text = answer.refusal;
        return answer;
    }
    std::vector<std::vector<const char *>> texture_tables;
    const cpu_render::RenderRequest request = the_request_of(scene, width, height, view.display(), &texture_tables);
    const cpu_render::RenderImage image = renderer->render(request);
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
    const std::uintmax_t bytes = std::filesystem::file_size(from_utf8(path), error);
    const std::string sha256 = sha256_file(path, &problem);
    if (error || sha256.empty()) {
        answer.refuse("render_frame: refusing: the picture on disk cannot be read back (" + io::quote(path) + ": " +
                      (error ? error.message() : problem) + ")");
        answer.reading.text = answer.refusal;
        return answer;
    }
    answer.outputs.push_back(OperatorOutput{"png", path, static_cast<long long>(bytes), sha256});
    const std::string line = the_frame_line(scene, request, image, *renderer, path, bytes, sha256);
    answer.reading.text = line;
    answer.log.assign(1, log_line(LogLevel::Ok, line));
    for (const std::string &drawn : image.log)
        answer.log.push_back(drawn);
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

//   cpu 那一格是渲染器库自带的：有 render_frame 的版本就有它。界面层那一版在调这里之前把自己那几格装进表里，
//   于是"这一版画得出什么"在参数那一格与绘制那一步是同一个答案。
void install_the_cpu_renderer_once() {
    for (const cpu_render::Renderer &renderer : cpu_render::cpu_renderers())
        (void)cpu_render::RendererRegistry::instance().add(renderer);
}

}

const char *the_width_parameter_summary() {
    return "the width of the canvas this call stands on, in the viewport's own logical pixels (the pair the pointer's"
           " coordinates are written in)";
}

const char *the_height_parameter_summary() {
    return "the height of the canvas this call stands on, in the viewport's own logical pixels (the pair the pointer's"
           " coordinates are written in)";
}

ViewportSite the_canvas_a_call_names(const Params &params, const std::string &op, std::string *refusal) {
    ViewportSite site;
    const bool named_width = param_named(params, "width");
    const bool named_height = param_named(params, "height");
    if (named_width) {
        if (const std::string bad = param_integer(params, op, "width", &site.width); !bad.empty()) {
            *refusal = bad;
            return ViewportSite();
        }
    }
    if (named_height) {
        if (const std::string bad = param_integer(params, op, "height", &site.height); !bad.empty()) {
            *refusal = bad;
            return ViewportSite();
        }
    }
    if (!named_width || !named_height) {
        *refusal = op + ": refusing: this call names no canvas (" +
                   (named_width ? std::string() : std::string("width")) +
                   (!named_width && !named_height ? std::string(" and ") : std::string()) +
                   (named_height ? std::string() : std::string("height")) +
                   " of the viewport that asked): a canvas belongs to the caller, so there is none to stand on; nothing"
                   " was done";
        return ViewportSite();
    }
    if (!site.known()) {
        *refusal = op + ": refusing: the canvas this call names is " + the_pixel_pair(site.width, site.height) +
                   " (both sides must be > 0), so it stands on no pixels; nothing was done";
        return ViewportSite();
    }
    return site;
}

void register_the_picture_family() {
    install_the_cpu_renderer_once();
    Operator pick = a_picture_operator("pick", OperatorVisibility::Visible, the_pick_under_a_pixel);
    pick.summary =
        "what one viewport pixel has under it, read now: the handle that holds the pixel (a bone marker - a circle for a"
        " bone that cannot translate and a square for one that can - a controller's marker, or the scene camera's gaze"
        " dot), the bone or controller it belongs to, the camera-space depth the choice was made on, how far the pixel"
        " is from that marker's centre, and how many markers this model puts under it at all. It picks the markers the"
        " overlay draws and nothing else: a pixel that holds no marker is answered as empty, which is not a failure;"
        " pick(x, y, width, height, model). The canvas it reads on is the pixel pair the call itself names: the window"
        " reads it off its own viewport widget and a script declares its own";
    pick.params = {
        OperatorParam{"width", false, the_width_parameter_summary(), "", ParamType::Integer, false},
        OperatorParam{"height", false, the_height_parameter_summary(), "", ParamType::Integer, false},
        OperatorParam{"x", true,
                      "the x coordinate of the viewport pixel to ask about, in the viewport widget's own pixels (origin"
                      " at the top left, the same pair the click itself reports)",
                      "", ParamType::Number},
        OperatorParam{"y", true,
                      "the y coordinate of the viewport pixel to ask about, in the viewport widget's own pixels"
                      " (origin at the top left, y downwards)",
                      "", ParamType::Number},
        OperatorParam{"model", false,
                      "which model this call is about, by the identity the readings report (#3); left out (or None)"
                      " means the model the selection stands on. A position is not an identity, and a name no model of"
                      " this scene carries is refused by name",
                      "", ParamType::Text}};
    pick.answer_data = AnswerData{
        "the pixel this call asked about, the handle under it (or that nothing is), and the candidate that decided it",
        {{"frame", DataType::Integer},
         {"pixel", DataType::Object, false, {{"x", DataType::Number}, {"y", DataType::Number}}},
         {"viewport", DataType::Object, false, {{"width", DataType::Integer}, {"height", DataType::Integer}}},
         {"model_index", DataType::Integer},
         {"model_identity", DataType::Text},
         {"model_name", DataType::Text},
         {"hit", DataType::Boolean},
         {"handle", DataType::Text, false, {}, "which family of handle holds the pixel: a marker, or the gaze dot"},
         {"shape", DataType::Text},
         {"bone", DataType::Integer},
         {"bone_name", DataType::Text},
         {"controller", DataType::Text},
         {"t", DataType::Number, false, {}, "the parameter along the handle, absent when nothing was hit"},
         {"depth", DataType::Number},
         {"pixel_distance", DataType::Number},
         {"marker_reach", DataType::Number},
         {"candidates", DataType::Integer},
         {"hits", DataType::Integer},
         {"camera_source", DataType::Text},
         {"problem", DataType::Text}}};
    add_operator(pick);

    Operator frame = a_picture_operator("render_frame", OperatorVisibility::Visible, the_frame_drawn_to_a_file);
    frame.summary =
        "draw the frame this session stands on into a PNG: the camera is the one this viewport looks through, the"
        " display switches are the ones this view already holds, nothing moves, and the answer names the file it wrote"
        " and the renderer that drew it: render_frame(output, width, height, device). Both renderers draw the batch"
        " this session's assembly hands over - one geometry, one material section, one overlay fact set - and the cpu"
        " raster reads no material field while the gpu one draws the whole material and the bone overlay. The picture"
        " is drawn at the size of the canvas this call stands on, and its bones are the store's own evaluation of that"
        " frame at the export rule's world, so the same value at the same frame draws the same bytes however the world"
        " got there. The picture is a product on disk: this call writes no cell of the three values and counts as no"
        " step of the undo history";
    frame.params = {
        OperatorParam{"output", true, "where the PNG is written (an empty path writes nothing)", "", ParamType::Text},
        OperatorParam{"width", false, the_width_parameter_summary(), "", ParamType::Integer, false},
        OperatorParam{"height", false, the_height_parameter_summary(), "", ParamType::Integer, false},
        OperatorParam{"device", false,
                      "the renderer this run draws with, one of the values cell (the renderer table this build"
                      " carries); without it this run draws with the cpu raster, and an override changes nothing"
                      " outside this one run",
                      the_renderers_this_build_carries(), ParamType::Text}};
    frame.rules_of_the_call = the_frame_the_call_names;
    add_operator(frame);
}

BonePixel the_pixel_of_a_bone(const EditData &edit, const session::View &view, ViewportSite site, int bone) {
    BonePixel out;
    out.width = site.width;
    out.height = site.height;
    out.bone = bone;
    if (site.width <= 0 || site.height <= 0) {
        out.refusal = "the pixels this call stands on are " + std::to_string(site.width) + "x" +
                      std::to_string(site.height) + " (a viewport of no pixels puts no bone on a pixel)";
        return out;
    }
    const session::CurrentModel standing = the_current_model(edit, view);
    if (!standing.present) {
        out.refusal = "nobody named a model and this scene has no current model (it holds " +
                      std::to_string(edit.models()) + " model instance(s)), so no bone of this scene stands on a pixel";
        return out;
    }
    bind_the_assets(edit);
    out.model = static_cast<int>(standing.index);
    out.model_cell = the_model_cell(edit, the_asset_of(edit, standing.index), standing.index);
    const ModelAsset *asset = the_asset_of(edit, standing.index);
    const MotionValue *motion = edit.motion_of(standing.index);
    if (asset == nullptr || motion == nullptr) {
        out.refusal = "the model this session stands on (" + out.model_cell +
                      ") names no file this run parsed, so it holds no skeleton and no bone of it stands on a pixel";
        return out;
    }
    if (bone < 0 || static_cast<std::size_t>(bone) >= asset->skeleton.bones.size()) {
        out.refusal = "no bone of " + out.model_cell + " carries the index " + std::to_string(bone) + " (its skeleton" +
                      " holds " + std::to_string(asset->skeleton.bones.size()) + " bone(s))";
        return out;
    }
    out.bone_name = asset->skeleton.bones[static_cast<std::size_t>(bone)].name;
    const FrameIndex frame = the_frame_this_session_stands_on(edit, view);
    out.frame = static_cast<int>(frame);
    const std::vector<ModelEvaluation> &poses = the_pose_the_picture_stands_on(edit, view, frame);
    if (standing.index >= poses.size() || poses[standing.index].bones.size() != asset->skeleton.bones.size()) {
        out.refusal = "the pose this frame answers does not line up with the skeleton of " + out.model_cell + " (" +
                      std::to_string(standing.index < poses.size() ? poses[standing.index].bones.size() : 0) +
                      " bone(s) against " + std::to_string(asset->skeleton.bones.size()) + ")";
        return out;
    }
    const values::SceneCamera camera = the_camera_the_viewport_looks_through(edit, view, frame);
    const ModelValue *held = edit.model_at(standing.index);
    const session::PickResult pick =
        session::pick_bone(held == nullptr ? 0 : held->model_identity(), *asset, *motion, poses[standing.index],
                           camera.camera, site.width, site.height, static_cast<float>(site.width) / 2.0f,
                           static_cast<float>(site.height) / 2.0f, frame, view.candidate());
    if (!pick.ok) {
        out.refusal = pick.error;
        return out;
    }
    if (static_cast<std::size_t>(bone) >= pick.candidates.size()) {
        out.refusal = "the pick of this frame answered no candidate for bone " + std::to_string(bone);
        return out;
    }
    const session::PickCandidate &candidate = pick.candidates[static_cast<std::size_t>(bone)];
    out.world = candidate.joint;
    out.pixel_x = candidate.marker_center.x;
    out.pixel_y = candidate.marker_center.y;
    out.ok = true;
    return out;
}
}
}
