module;

#include <algorithm>
#include <cstddef>
#include <cstdint>
#include <iterator>
#include <string>
#include <string_view>
#include <utility>
#include <vector>

module mmdm.format;

import mmdm.sha256;
import mmdm.text;

namespace mmdm {
namespace format {

namespace {

std::string reading_failed(const std::string &why) {
    return TextBuilder().literal("[FAIL] project: reading the project file failed: ").literal(why).take();
}

std::string writing_failed(const std::string &why) {
    return TextBuilder().literal("[FAIL] project: writing the project file failed: ").literal(why).take();
}

bool fail(std::string *error, const std::string &why) {
    if (error != nullptr)
        *error = why;
    return false;
}

std::string model_path(std::size_t index) {
    return TextBuilder().literal("project.scene.models[").integer(static_cast<long long>(index)).literal("]").take();
}

//   The rules no single row can state: an identity names one model in the array, a reference names a file, and this
//   build has one implementation of frame numbers.
bool check_document(const ProjectDocument &doc, std::string *why) {
    if (doc.scene.timeline.fps != kTimelineFPS) {
        *why = TextBuilder()
                   .literal("the field 'project.scene.timeline.fps' is ")
                   .integer(doc.scene.timeline.fps)
                   .literal(", and this build has one implementation of frame number -> time (")
                   .integer(kTimelineFPS)
                   .literal("): reading these frame numbers by another fps is refused")
                   .take();
        return false;
    }
    const std::vector<ProjectModel> &models = doc.scene.models;
    for (std::size_t index = 0; index < models.size(); index++) {
        const ProjectModel &model = models[index];
        const std::string at = model_path(index);
        if (model.reference.empty()) {
            *why = TextBuilder()
                       .literal(at)
                       .literal(".reference is an empty string: a model reference cannot be empty")
                       .take();
            return false;
        }
        for (std::size_t earlier = 0; earlier < index; earlier++) {
            if (models[earlier].identity != model.identity)
                continue;
            *why = TextBuilder()
                       .literal(at)
                       .literal(".identity=")
                       .integer(model.identity)
                       .literal(" is already the identity of ")
                       .literal(model_path(earlier))
                       .literal(": two model instances must not share one identity (the project, the undo record and "
                                "the readings name a model by it, so one number would name two models)")
                       .take();
            return false;
        }
    }
    return true;
}

}

const char *encoding_name(Encoding encoding) { return kEncodingNames[static_cast<std::size_t>(encoding)]; }

bool encoding_from_name(std::string_view name, Encoding *encoding) {
    if (encoding == nullptr)
        return false;
    for (std::size_t at = 0; at < std::size(kEncodingNames); at++) {
        if (name != kEncodingNames[at])
            continue;
        *encoding = static_cast<Encoding>(at);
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
    std::string problem;
    std::string written;
    const bool ok =
        encoding == Encoding::Binary ? write_binary(doc, &written, &problem) : write_text(doc, &written, &problem);
    if (!ok)
        return fail(error, writing_failed(problem));
    out->assign(written.begin(), written.end());
    return true;
}

//   Which encoding a file is in is its own first eight bytes and nothing else: a name on disk, an extension or the
//   call that wrote it are not part of the file, so a text file renamed to a binary name still reads as text.
bool held_as_binary(const std::vector<std::uint8_t> &bytes) {
    static constexpr std::uint8_t magic[8] = {0x4D, 0x4D, 0x44, 0x4D, 0x50, 0x52, 0x4A, 0x00};
    if (bytes.size() < sizeof(magic))
        return false;
    return std::equal(std::begin(magic), std::end(magic), bytes.begin());
}

bool read_project(const std::vector<std::uint8_t> &bytes, ProjectDocument *out, std::string *error) {
    if (out == nullptr)
        return fail(error, reading_failed("internal error: no receiving buffer"));
    ProjectDocument doc;
    std::string problem;
    const std::string raw(bytes.begin(), bytes.end());
    const bool ok = held_as_binary(bytes) ? read_binary(raw, &doc, &problem) : read_text(raw, &doc, &problem);
    if (!ok)
        return fail(error, reading_failed(problem));
    if (!check_document(doc, &problem))
        return fail(error, reading_failed(problem));
    *out = std::move(doc);
    return true;
}

}
}
