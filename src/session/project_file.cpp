#include "session/project_file.h"

#include "io/json_writer.h"
#include "report/digest.h"

#include <cmath>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <filesystem>
#include <string>
#include <vector>

#include "session/project_file_internal.h"

using namespace mmdm::gui::project_file_detail;

namespace mmdm {
namespace gui {

std::string project_hex_encode(const std::string &bytes) {
    std::string out;
    out.reserve(bytes.size() * 2);
    for (unsigned char byte : bytes) {
        out.push_back(kHexDigits[(byte >> 4) & 0x0F]);
        out.push_back(kHexDigits[byte & 0x0F]);
    }
    return out;
}

bool project_hex_decode(const std::string &text, std::string *bytes, std::string *error) {
    const auto fail = [&](const std::string &message) {
        if (error != nullptr)
            *error = message;
        return false;
    };
    if (bytes == nullptr)
        return fail("internal error: no receiving buffer");
    if (text.size() % 2 != 0) {
        return fail("the length " + std::to_string(text.size()) + " is odd (every byte needs two hex digits)");
    }
    bytes->clear();
    bytes->reserve(text.size() / 2);
    for (std::size_t i = 0; i < text.size(); i += 2) {
        const int high = hex_value(text[i]);
        const int low = hex_value(text[i + 1]);
        if (high < 0 || low < 0) {
            return fail("line " + std::to_string(i) + " is not hexadecimal from character " + text.substr(i, 2));
        }
        bytes->push_back(static_cast<char>((high << 4) | low));
    }
    return true;
}

const char *project_blob_carrier(const std::string &bytes) { return utf8_is_valid(bytes) ? "text" : "hex"; }

std::string project_relative_reference(const std::string &from_file, const std::string &target) {
    const std::filesystem::path from_dir = std::filesystem::absolute(from_file).lexically_normal().parent_path();
    const std::filesystem::path absolute = std::filesystem::absolute(target).lexically_normal();
    const std::filesystem::path relative = absolute.lexically_relative(from_dir);
    return (relative.empty() ? absolute : relative).generic_string();
}

std::string project_resolve_reference(const std::string &from_file, const std::string &reference) {
    std::filesystem::path text = std::filesystem::path(reference).lexically_normal();
    if (text.is_absolute())
        return text.make_preferred().string();
    const std::filesystem::path from_dir = std::filesystem::absolute(from_file).lexically_normal().parent_path();
    std::filesystem::path resolved = (from_dir / text).lexically_normal();
    return resolved.make_preferred().string();
}

bool project_write(const ProjectDocument &doc, std::string *out, std::string *error) {
    const auto fail = [&](const std::string &message) {
        if (error != nullptr)
            *error = "[FAIL] project: writing the project file failed:" + message;
        return false;
    };
    std::string message;
    if (!document_is_finite(doc, &message))
        return fail(message);

    JsonNode root = j_object();
    add_member(&root, "format", j_string(doc.format));

    JsonNode scene = j_object();
    JsonNode models = j_array();
    for (const ProjectModel &model : doc.models) {
        JsonNode item = j_object();
        add_text_or_hex(&item, "reference", model.reference);
        add_text_or_hex(&item, "motion_source", model.motion_source);
        JsonNode transform = j_object();
        add_vec3(&transform, "translation", model.transform.translation);
        add_vec4(&transform, "rotation", model.transform.rotation);
        add_unknowns(&transform, doc.transform_unknown);
        add_member(&item, "transform", std::move(transform));
        add_member(&item, "motion", motion_to_json(model.motion));
        add_unknowns(&item, model.unknown);
        models.items.push_back(std::move(item));
    }
    add_member(&scene, "models", std::move(models));

    JsonNode objects = j_array();
    for (const SceneObject &object : doc.objects) {
        JsonNode item = j_object();
        add_member(&item, "kind",
                   j_string(object.kind == SceneObject::Kind::Accessory ? "accessory" : "model-instance"));
        add_member(&item, "index", j_int(static_cast<long long>(object.index)));
        add_text_or_hex(&item, "name", object.name);
        objects.items.push_back(std::move(item));
    }
    add_member(&scene, "objects", std::move(objects));
    add_member(&scene, "camera_keys", camera_keys_to_json(doc.scene_camera_keys));

    JsonNode timeline = j_object();
    add_member(&timeline, "fps", j_int(doc.fps));
    add_member(&timeline, "start", j_int(doc.start_frame));
    add_member(&timeline, "end", j_int(doc.end_record));
    add_member(&timeline, "end_live", j_int(doc.end_live));
    add_unknowns(&timeline, doc.timeline_unknown);
    add_member(&scene, "timeline", std::move(timeline));

    JsonNode physics = j_object();
    add_vec3(&physics, "gravity", doc.gravity);
    add_member(&scene, "physics", std::move(physics));

    add_unknowns(&scene, doc.scene_unknown);
    add_member(&root, "scene", std::move(scene));

    JsonNode viewport = j_object();
    add_member(&viewport, "camera_aspect", j_float(doc.viewport.camera_aspect));
    add_member(&viewport, "frame", j_int(doc.viewport.frame));
    add_unknowns(&viewport, doc.viewport.unknown);
    add_member(&root, "viewport", std::move(viewport));

    JsonNode session = j_object();
    add_text_or_hex(&session, "profile", doc.session.profile);
    add_member(&session, "substeps", j_int(doc.session.substeps));
    add_member(&session, "frame_cache", j_bool(doc.session.frame_cache));
    add_unknowns(&session, doc.session.unknown);
    add_member(&root, "session", std::move(session));

    JsonNode graph = j_object();
    add_member(&graph, "present", j_bool(doc.graph.present));
    if (doc.graph.present) {
        add_text_or_hex(&graph, "format", doc.graph.format);
        add_text_or_hex(&graph, "source", doc.graph.source);
        add_text_or_hex(&graph, "text", doc.graph.bytes);
        add_member(&graph, "bytes", j_int(static_cast<long long>(doc.graph.bytes.size())));
        add_member(&graph, "sha256", j_string(sha256_of_text(doc.graph.bytes)));
    }
    add_unknowns(&graph, doc.graph.unknown);
    add_member(&root, "ik_graph", std::move(graph));

    add_unknowns(&root, doc.unknown);

    std::string text;
    std::string print_error;
    if (!print_node(root, 0, &text, &print_error))
        return fail(print_error);
    text += "\n";
    *out = std::move(text);
    if (error != nullptr)
        error->clear();
    return true;
}

bool project_read(const std::string &text, ProjectDocument *out, std::string *error) {
    const auto fail = [&](const std::string &message) {
        if (error != nullptr)
            *error = "[FAIL] project: reading the project file failed:" + message;
        return false;
    };
    if (out == nullptr)
        return fail("internal error: no receiving buffer");

    JsonNode root;
    std::string parse_error;
    if (!JsonParser(text).parse(&root, &parse_error))
        return fail(parse_error);
    if (root.kind != JsonNode::Kind::Object)
        return fail("the top level is not an object");

    ProjectDocument doc;
    ObjReader top = at_path(root, "project");

    std::string format;
    if (!top.get_text("format", &format))
        return fail("required field 'project.format' is missing");
    const std::size_t slash = format.rfind('/');
    if (slash == std::string::npos || format.compare(0, slash, kProjectFormatName) != 0) {
        return fail("format='" + format + "' is not recognised (this program knows '" + kProjectFormatName +
                    "/<version>')");
    }
    const std::string version_text = format.substr(slash + 1);
    bool digits = !version_text.empty();
    for (char c : version_text) {
        if (c < '0' || c > '9')
            digits = false;
    }
    if (!digits)
        return fail("format='" + format + " the version in it is not a decimal integer");
    const long long version = std::strtoll(version_text.c_str(), nullptr, 10);
    if (version > kProjectFormatVersion) {
        return fail(
            "the format= of this project file is '" + format + "', which is NEWER than what this program knows ('" +
            kProjectFormat + "' - version " + std::to_string(version) + " > " + std::to_string(kProjectFormatVersion) +
            "): reading it is refused - reading a version this program does not know would silently drop the unknown fields it holds");
    }
    if (version < kProjectFormatVersion) {
        return fail(
            "the format= of this project file is '" + format + "', which is OLDER than what this program knows ('" +
            kProjectFormat + "', version " + std::to_string(version) + " < " + std::to_string(kProjectFormatVersion) +
            "): the constraint graph a version " + std::to_string(version) +
            " project carries is a version 1 graph, whose per frame takeover account has no home in this build (a "
            "frame is driven by a controller when the motion carries that controller's key), and there is no upgrade "
            "path that would say where that account went: reading it is refused by name rather than silently "
            "dropping the account (re-derive the graph with ik_graph_from_model / build_ik_graph and key the "
            "controllers you grabbed)");
    }
    doc.format = format;

    const JsonNode *scene_value = top.get_object("scene", nullptr);
    if (scene_value == nullptr)
        return fail("required field 'project.scene' is missing (or it is not an object)");
    ObjReader scene = child(top, "scene", *scene_value);
    static const std::vector<std::string> scene_keys = {"models", "objects", "camera_keys", "timeline", "physics"};

    const JsonNode *models = nullptr;
    if (!scene.get_array("models", &models))
        return fail("required field 'project.scene.models' is missing (or it is not an array)");
    if (models->items.empty()) {
        return fail(
            "scene.models is empty: a project file needs at least one model instance (a model reference cannot be empty)");
    }
    for (std::size_t i = 0; i < models->items.size(); i++) {
        const std::string path = "project.scene.models[" + std::to_string(i) + "]";
        const JsonNode &value = models->items[i];
        std::string message;
        if (value.kind != JsonNode::Kind::Object)
            return fail("the field '" + path + "' wants an object");
        ObjReader reader = at_path(value, path);
        ProjectModel model;
        if (!reader.get_text_or_hex("reference", &model.reference, &message))
            return fail(message);
        if (model.reference.empty())
            return fail(path + ".reference is an empty string: a model reference cannot be empty");
        if (!reader.get_text_or_hex("motion_source", &model.motion_source, &message)) {
            return fail(message);
        }
        const JsonNode *transform_value = reader.get_object("transform", &message);
        if (transform_value == nullptr)
            return fail(message);
        ObjReader transform = child(reader, "transform", *transform_value);
        static const std::vector<std::string> transform_keys = {"translation", "rotation"};
        doc.transform_unknown = collect_unknown(*transform_value, transform_keys);
        if (!transform.get_vec3("translation", &model.transform.translation, &message)) {
            return fail(message);
        }
        if (!transform.get_vec4("rotation", &model.transform.rotation, &message))
            return fail(message);
        const JsonNode *motion = reader.get_object("motion", &message);
        if (motion == nullptr) {
            return fail(
                "the field '" + path +
                ".motion' is missing or is not an object (the motion itself MUST be embedded in the project file)");
        }
        if (!motion_from_json(reader, *motion, &model.motion, &message))
            return fail(message);
        model.unknown = collect_unknown(
            value, {"reference", "reference_hex", "motion_source", "motion_source_hex", "transform", "motion"});
        doc.models.push_back(std::move(model));
    }

    const JsonNode *objects = nullptr;
    if (!scene.get_array("objects", &objects)) {
        return fail("required field 'project.scene.objects' is missing (or it is not an array)");
    }
    for (std::size_t i = 0; i < objects->items.size(); i++) {
        const std::string path = "project.scene.objects[" + std::to_string(i) + "]";
        const JsonNode &value = objects->items[i];
        std::string message;
        if (value.kind != JsonNode::Kind::Object)
            return fail("the field '" + path + "' wants an object");
        ObjReader reader = at_path(value, path);
        static const std::vector<std::string> object_keys = {"kind", "index", "name", "name_hex"};
        if (!refuse_unknown(value, object_keys, path, &message))
            return fail(message);
        SceneObject object;
        std::string kind;
        if (!reader.get_text("kind", &kind, &message))
            return fail(message);
        if (kind == "model-instance") {
            object.kind = SceneObject::Kind::ModelInstance;
        } else if (kind == "accessory") {
            object.kind = SceneObject::Kind::Accessory;
        } else {
            return fail("the field '" + path + ".kind' = '" + kind +
                        "' is not recognised (only model-instance / accessory are)");
        }
        long long index = 0;
        if (!reader.get_int("index", &index, &message))
            return fail(message);
        if (index < 0)
            return fail("the field '" + path + ".index' is negative");
        object.index = static_cast<std::size_t>(index);
        if (!reader.get_text_or_hex("name", &object.name, &message))
            return fail(message);
        doc.objects.push_back(std::move(object));
    }

    {
        std::string message;
        if (!camera_keys_from_json(scene, "camera_keys", &doc.scene_camera_keys, &message)) {
            return fail(message);
        }
    }

    const JsonNode *timeline_value = scene.get_object("timeline", nullptr);
    if (timeline_value == nullptr)
        return fail("required field 'project.scene.timeline' is missing (or it is not an object)");
    ObjReader timeline = child(scene, "timeline", *timeline_value);
    {
        std::string message;
        static const std::vector<std::string> timeline_keys = {"fps", "start", "end", "end_live"};
        doc.timeline_unknown = collect_unknown(*timeline_value, timeline_keys);
        long long number = 0;
        if (!timeline.get_int("fps", &number, &message))
            return fail(message);
        doc.fps = static_cast<int>(number);
        if (!timeline.get_int("start", &number, &message))
            return fail(message);
        doc.start_frame = static_cast<int>(number);
        if (!timeline.get_int("end", &number, &message))
            return fail(message);
        doc.end_record = static_cast<int>(number);
        if (!timeline.get_int("end_live", &number, &message))
            return fail(message);
        doc.end_live = static_cast<int>(number);
    }

    const JsonNode *physics_value = scene.get_object("physics", nullptr);
    if (physics_value == nullptr)
        return fail("required field 'project.scene.physics' is missing (or it is not an object)");
    {
        ObjReader physics = child(scene, "physics", *physics_value);
        std::string message;
        static const std::vector<std::string> physics_keys = {"gravity"};
        if (!refuse_unknown(*physics_value, physics_keys, physics.path, &message))
            return fail(message);
        if (!physics.get_vec3("gravity", &doc.gravity, &message))
            return fail(message);
    }

    doc.scene_unknown = collect_unknown(*scene_value, scene_keys);

    const JsonNode *viewport_value = top.get_object("viewport", nullptr);
    if (viewport_value == nullptr)
        return fail("required field 'project.viewport' is missing (or it is not an object)");
    {
        ObjReader viewport = child(top, "viewport", *viewport_value);
        std::string message;
        static const std::vector<std::string> viewport_keys = {"camera_aspect", "frame"};
        if (!viewport.get_float("camera_aspect", &doc.viewport.camera_aspect, &message))
            return fail(message);
        if (!(doc.viewport.camera_aspect > 0.0f)) {
            return fail("viewport.camera_aspect must be a number > 0 (width / height)");
        }
        long long number = 0;
        if (!viewport.get_int("frame", &number, &message))
            return fail(message);
        doc.viewport.frame = static_cast<int>(number);
        doc.viewport.unknown = collect_unknown(*viewport_value, viewport_keys);
    }

    const JsonNode *session_value = top.get_object("session", nullptr);
    if (session_value == nullptr)
        return fail("required field 'project.session' is missing (or it is not an object)");
    {
        ObjReader session = child(top, "session", *session_value);
        std::string message;
        static const std::vector<std::string> session_keys = {"profile", "profile_hex", "substeps", "frame_cache"};
        if (!session.get_text_or_hex("profile", &doc.session.profile, &message))
            return fail(message);
        long long number = 0;
        if (!session.get_int("substeps", &number, &message))
            return fail(message);
        doc.session.substeps = static_cast<int>(number);
        if (!session.get_bool("frame_cache", &doc.session.frame_cache, &message))
            return fail(message);
        doc.session.unknown = collect_unknown(*session_value, session_keys);
    }

    const JsonNode *graph_value = top.get_object("ik_graph", nullptr);
    if (graph_value == nullptr)
        return fail("required field 'project.ik_graph' is missing (or it is not an object)");
    {
        ObjReader graph = child(top, "ik_graph", *graph_value);
        std::string message;
        static const std::vector<std::string> graph_keys = {"present", "format",   "format_hex", "source", "source_hex",
                                                            "text",    "text_hex", "bytes",      "sha256"};
        if (!graph.get_bool("present", &doc.graph.present, &message))
            return fail(message);
        if (doc.graph.present) {
            if (!graph.get_text_or_hex("format", &doc.graph.format, &message))
                return fail(message);
            if (!graph.get_text_or_hex("source", &doc.graph.source, &message))
                return fail(message);
            const JsonNode *plain = graph.find("text");
            const JsonNode *encoded = graph.find("text_hex");
            if (plain != nullptr && encoded != nullptr) {
                return fail("the blob carrier of ik_graph must be EXACTLY one of (text / text_hex), both are present");
            }
            if (plain == nullptr && encoded == nullptr) {
                return fail("ik_graph has no blob carrier (text or text_hex): present=true requires content");
            }
            if (plain != nullptr) {
                if (plain->kind != JsonNode::Kind::String)
                    return fail("ik_graph.text wants a string");
                doc.graph.bytes = plain->text;
            } else {
                if (encoded->kind != JsonNode::Kind::String)
                    return fail("ik_graph.text_hex wants a string");
                std::string decode_error;
                if (!project_hex_decode(encoded->text, &doc.graph.bytes, &decode_error)) {
                    return fail("ik_graph.text_hex is not a hex byte stream:" + decode_error);
                }
            }
            long long size = 0;
            if (!graph.get_int("bytes", &size, &message))
                return fail(message);
            std::string digest;
            if (!graph.get_text("sha256", &digest, &message))
                return fail(message);
            if (size != static_cast<long long>(doc.graph.bytes.size())) {
                return fail(
                    "ik_graph.bytes=" + std::to_string(size) + " does not match the actual length of the blob " +
                    std::to_string(doc.graph.bytes.size()) +
                    ": this file contradicts itself, rather not read than silently use a graph of unknown provenance");
            }
            const std::string actual = sha256_of_text(doc.graph.bytes);
            if (digest != actual) {
                return fail(
                    "ik_graph.sha256=" + digest + " does not match the actual sha256 of the blob=" + actual +
                    ": this file contradicts itself, rather not read than silently use a graph of unknown provenance");
            }
        }
        doc.graph.unknown = collect_unknown(*graph_value, graph_keys);
    }

    doc.unknown = collect_unknown(root, {"format", "scene", "viewport", "session", "ik_graph"});

    *out = std::move(doc);
    if (error != nullptr)
        error->clear();
    return true;
}

}
}
