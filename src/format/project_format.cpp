#include "format/project_format.h"

#include "core/sha256.h"
#include "format/project_codec.h"
#include "format/project_layout.h"

#include <utility>

namespace mmdm {
namespace format {

namespace {

std::string reading_failed(const std::string &why) { return "[FAIL] project: reading the project file failed: " + why; }

std::string writing_failed(const std::string &why) { return "[FAIL] project: writing the project file failed: " + why; }

bool fail(std::string *error, const std::string &why) {
    if (error != nullptr)
        *error = why;
    return false;
}

std::string model_path(std::size_t index) { return "project.scene.models[" + std::to_string(index) + "]"; }

//   The rules no single row can state: an identity names one model in the array, a reference names a file, and this
//   build has one implementation of frame numbers.
bool check_document(const ProjectDocument &doc, std::string *why) {
    if (doc.scene.timeline.fps != kTimelineFPS) {
        *why = "the field 'project.scene.timeline.fps' is " + std::to_string(doc.scene.timeline.fps) +
               ", and this build has one implementation of frame number -> time (" + std::to_string(kTimelineFPS) +
               "): reading these frame numbers by another fps is refused";
        return false;
    }
    const std::vector<ProjectModel> &models = doc.scene.models;
    for (std::size_t index = 0; index < models.size(); index++) {
        const ProjectModel &model = models[index];
        const std::string at = model_path(index);
        if (model.reference.empty()) {
            *why = at + ".reference is an empty string: a model reference cannot be empty";
            return false;
        }
        for (std::size_t earlier = 0; earlier < index; earlier++) {
            if (models[earlier].identity != model.identity)
                continue;
            *why = at + ".identity=" + std::to_string(model.identity) + " is already the identity of " +
                   model_path(earlier) +
                   ": two model instances must not share one identity (the project, the undo record and the readings"
                   " name a model by it, so one number would name two models)";
            return false;
        }
    }
    return true;
}

std::size_t key_count(const Motion &motion) {
    std::size_t keys = motion.camera_keyframes.size();
    keys += motion.bone_keyframe_count();
    keys += motion.morph_keyframe_count();
    keys += motion.ik_keyframe_count();
    keys += motion.controller_keyframe_count();
    return keys;
}

//   The table has no row for a motion yet, so a model that carries keys would be written without them. Refused by name
//   until the motion has rows: the one gap this shape has, and it closes rather than widens.
bool refuse_keys(const ProjectDocument &doc, std::string *why) {
    for (std::size_t index = 0; index < doc.scene.models.size(); index++) {
        const ProjectModel &model = doc.scene.models[index];
        if (model.motion.empty())
            continue;
        *why = "the model at '" + model_path(index) + "' carries " + std::to_string(key_count(model.motion)) +
               " key(s), and this build's layout has no row for a motion yet: it would write the scene without them,"
               " so the project is refused instead of saved without its keys";
        return false;
    }
    return true;
}

}

const char *encoding_name(Encoding encoding) { return encoding == Encoding::Text ? "text" : "binary"; }

bool encoding_from_name(std::string_view name, Encoding *encoding) {
    if (encoding == nullptr)
        return false;
    if (name == "text") {
        *encoding = Encoding::Text;
        return true;
    }
    if (name == "binary") {
        *encoding = Encoding::Binary;
        return true;
    }
    return false;
}

std::string_view format_number() {
    static const std::string number = [] {
        const std::string text = canonical_text();
        Sha256 hash;
        hash.update(text.data(), text.size());
        std::uint8_t digest[32];
        hash.digest(digest);
        std::string out(8, '0');
        for (std::size_t i = 0; i < 4; i++) {
            out[i * 2] = kHexDigits[(digest[i] >> 4) & 0xF];
            out[i * 2 + 1] = kHexDigits[digest[i] & 0xF];
        }
        return out;
    }();
    return number;
}

bool write_project(const ProjectDocument &doc, Encoding encoding, std::vector<std::uint8_t> *out, std::string *error) {
    if (out == nullptr)
        return fail(error, writing_failed("internal error: no receiving buffer"));
    if (encoding != Encoding::Text) {
        return fail(error, writing_failed(std::string("the '") + encoding_name(encoding) +
                                          "' encoding is not in this build: it writes the text encoding only"));
    }
    std::string problem;
    if (!refuse_keys(doc, &problem))
        return fail(error, writing_failed(problem));
    std::string text;
    if (!write_text(doc, &text, &problem))
        return fail(error, writing_failed(problem));
    out->assign(text.begin(), text.end());
    return true;
}

bool read_project(const std::vector<std::uint8_t> &bytes, ProjectDocument *out, std::string *error) {
    if (out == nullptr)
        return fail(error, reading_failed("internal error: no receiving buffer"));
    ProjectDocument doc;
    std::string problem;
    if (!read_text(std::string(bytes.begin(), bytes.end()), &doc, &problem))
        return fail(error, reading_failed(problem));
    if (!check_document(doc, &problem))
        return fail(error, reading_failed(problem));
    *out = std::move(doc);
    return true;
}

}
}
