import mmdm.types;
import mmdm.text;
#include "io/nanoem_support.h"

#include "core/model_asset.h"
#include "core/path_text.h"

#include <cstring>
#include <filesystem>
#include <fstream>

namespace mmdm {
namespace nanoem_support {
namespace {

struct StatusName {
    nanoem_status_t code;
    const char *name;
};

const StatusName kStatusNames[] = {
    {NANOEM_STATUS_SUCCESS, "NANOEM_STATUS_SUCCESS"},
    {NANOEM_STATUS_ERROR_MALLOC_FAILED, "NANOEM_STATUS_ERROR_MALLOC_FAILED"},
    {NANOEM_STATUS_ERROR_REALLOC_FAILED, "NANOEM_STATUS_ERROR_REALLOC_FAILED"},
    {NANOEM_STATUS_ERROR_NULL_OBJECT, "NANOEM_STATUS_ERROR_NULL_OBJECT"},
    {NANOEM_STATUS_ERROR_BUFFER_END, "NANOEM_STATUS_ERROR_BUFFER_END"},
    {NANOEM_STATUS_ERROR_DECODE_UNICODE_STRING_FAILED, "NANOEM_STATUS_ERROR_DECODE_UNICODE_STRING_FAILED"},
    {NANOEM_STATUS_ERROR_ENCODE_UNICODE_STRING_FAILED, "NANOEM_STATUS_ERROR_ENCODE_UNICODE_STRING_FAILED"},
    {NANOEM_STATUS_ERROR_INVALID_SIGNATURE, "NANOEM_STATUS_ERROR_INVALID_SIGNATURE"},
    {NANOEM_STATUS_ERROR_MODEL_VERTEX_CORRUPTED, "NANOEM_STATUS_ERROR_MODEL_VERTEX_CORRUPTED"},
    {NANOEM_STATUS_ERROR_MODEL_FACE_CORRUPTED, "NANOEM_STATUS_ERROR_MODEL_FACE_CORRUPTED"},
    {NANOEM_STATUS_ERROR_MODEL_MATERIAL_CORRUPTED, "NANOEM_STATUS_ERROR_MODEL_MATERIAL_CORRUPTED"},
    {NANOEM_STATUS_ERROR_MODEL_BONE_CORRUPTED, "NANOEM_STATUS_ERROR_MODEL_BONE_CORRUPTED"},
    {NANOEM_STATUS_ERROR_MODEL_CONSTRAINT_CORRUPTED, "NANOEM_STATUS_ERROR_MODEL_CONSTRAINT_CORRUPTED"},
    {NANOEM_STATUS_ERROR_MODEL_TEXTURE_CORRUPTED, "NANOEM_STATUS_ERROR_MODEL_TEXTURE_CORRUPTED"},
    {NANOEM_STATUS_ERROR_MODEL_MORPH_CORRUPTED, "NANOEM_STATUS_ERROR_MODEL_MORPH_CORRUPTED"},
    {NANOEM_STATUS_ERROR_MODEL_LABEL_CORRUPTED, "NANOEM_STATUS_ERROR_MODEL_LABEL_CORRUPTED"},
    {NANOEM_STATUS_ERROR_MODEL_RIGID_BODY_CORRUPTED, "NANOEM_STATUS_ERROR_MODEL_RIGID_BODY_CORRUPTED"},
    {NANOEM_STATUS_ERROR_MODEL_JOINT_CORRUPTED, "NANOEM_STATUS_ERROR_MODEL_JOINT_CORRUPTED"},
    {NANOEM_STATUS_ERROR_PMD_ENGLISH_CORRUPTED, "NANOEM_STATUS_ERROR_PMD_ENGLISH_CORRUPTED"},
    {NANOEM_STATUS_ERROR_PMX_INFO_CORRUPUTED, "NANOEM_STATUS_ERROR_PMX_INFO_CORRUPUTED"},
    {NANOEM_STATUS_ERROR_MODEL_SOFT_BODY_CORRUPTED, "NANOEM_STATUS_ERROR_MODEL_SOFT_BODY_CORRUPTED"},
    {NANOEM_STATUS_ERROR_MODEL_VERSION_INCOMPATIBLE, "NANOEM_STATUS_ERROR_MODEL_VERSION_INCOMPATIBLE"},
    {NANOEM_STATUS_ERROR_MOTION_TARGET_NAME_CORRUPTED, "NANOEM_STATUS_ERROR_MOTION_TARGET_NAME_CORRUPTED"},
    {NANOEM_STATUS_ERROR_MOTION_BONE_KEYFRAME_CORRUPTED, "NANOEM_STATUS_ERROR_MOTION_BONE_KEYFRAME_CORRUPTED"},
    {NANOEM_STATUS_ERROR_MOTION_CAMERA_KEYFRAME_CORRUPTED, "NANOEM_STATUS_ERROR_MOTION_CAMERA_KEYFRAME_CORRUPTED"},
    {NANOEM_STATUS_ERROR_MOTION_LIGHT_KEYFRAME_CORRUPTED, "NANOEM_STATUS_ERROR_MOTION_LIGHT_KEYFRAME_CORRUPTED"},
    {NANOEM_STATUS_ERROR_MOTION_MODEL_KEYFRAME_CORRUPTED, "NANOEM_STATUS_ERROR_MOTION_MODEL_KEYFRAME_CORRUPTED"},
    {NANOEM_STATUS_ERROR_MOTION_MORPH_KEYFRAME_CORRUPTED, "NANOEM_STATUS_ERROR_MOTION_MORPH_KEYFRAME_CORRUPTED"},
    {NANOEM_STATUS_ERROR_MOTION_SELF_SHADOW_KEYFRAME_CORRUPTED,
     "NANOEM_STATUS_ERROR_MOTION_SELF_SHADOW_KEYFRAME_CORRUPTED"},
};

}

Factory::Factory() {
    nanoem_status_t status = NANOEM_STATUS_SUCCESS;
    factory_ = nanoemUnicodeStringFactoryCreateEXT(&status);
    if (factory_ == nullptr) {
        error_ = TextBuilder()
                     .literal("cannot create the nanoem unicode string factory (")
                     .literal(status_text(status))
                     .literal(")")
                     .take();
    }
}

Factory::~Factory() {
    if (factory_ != nullptr) {
        nanoemUnicodeStringFactoryDestroyEXT(factory_);
        factory_ = nullptr;
    }
}

Buffer::Buffer(const std::uint8_t *data, std::size_t size) {
    nanoem_status_t status = NANOEM_STATUS_SUCCESS;
    buffer_ =
        nanoemBufferCreate(reinterpret_cast<const nanoem_u8_t *>(data), static_cast<nanoem_rsize_t>(size), &status);
    if (buffer_ == nullptr) {
        error_ =
            TextBuilder().literal("cannot create a nanoem buffer (").literal(status_text(status)).literal(")").take();
    }
}

Buffer::~Buffer() {
    if (buffer_ != nullptr) {
        nanoemBufferDestroy(buffer_);
        buffer_ = nullptr;
    }
}

std::size_t Buffer::offset() const {
    return buffer_ != nullptr ? static_cast<std::size_t>(nanoemBufferGetOffset(buffer_)) : 0;
}

std::size_t Buffer::length() const {
    return buffer_ != nullptr ? static_cast<std::size_t>(nanoemBufferGetLength(buffer_)) : 0;
}

Model::Model(nanoem_unicode_string_factory_t *factory) {
    nanoem_status_t status = NANOEM_STATUS_SUCCESS;
    model_ = nanoemModelCreate(factory, &status);
}

Model::~Model() {
    if (model_ != nullptr) {
        nanoemModelDestroy(model_);
        model_ = nullptr;
    }
}

Motion::Motion(nanoem_unicode_string_factory_t *factory) {
    nanoem_status_t status = NANOEM_STATUS_SUCCESS;
    motion_ = nanoemMotionCreate(factory, &status);
}

Motion::~Motion() {
    if (motion_ != nullptr) {
        nanoemMotionDestroy(motion_);
        motion_ = nullptr;
    }
}

std::string to_utf8(nanoem_unicode_string_factory_t *factory, const nanoem_unicode_string_t *string) {
    if (factory == nullptr || string == nullptr) {
        return std::string();
    }
    nanoem_status_t status = NANOEM_STATUS_SUCCESS;
    nanoem_rsize_t length = 0;
    nanoem_u8_t *bytes =
        nanoemUnicodeStringFactoryGetByteArrayEncoding(factory, string, &length, NANOEM_CODEC_TYPE_UTF8, &status);
    if (bytes == nullptr) {
        return std::string();
    }
    std::size_t size = static_cast<std::size_t>(length);
    if (size > 0 && bytes[size - 1] == '\0') {
        size -= 1;
    }
    std::string result(reinterpret_cast<const char *>(bytes), size);
    nanoemUnicodeStringFactoryDestroyByteArray(factory, bytes);
    return result;
}

std::string status_text(nanoem_status_t status) {
    for (const auto &entry : kStatusNames) {
        if (entry.code == status) {
            return TextBuilder()
                .literal(entry.name)
                .literal(" (")
                .integer(static_cast<long long>(status))
                .literal(")")
                .take();
        }
    }
    return TextBuilder().literal("nanoem status ").integer(static_cast<long long>(status)).take();
}

bool read_binary_file(const std::string &path, std::vector<std::uint8_t> &out, std::string &error) {
    std::error_code ec;
    const std::filesystem::path fs_path = from_utf8(path);
    if (!std::filesystem::exists(fs_path, ec)) {
        error = TextBuilder().literal("file not found: ").literal(path).take();
        return false;
    }
    const std::uintmax_t size = std::filesystem::file_size(fs_path, ec);
    if (ec) {
        error = TextBuilder()
                    .literal("cannot stat file: ")
                    .literal(path)
                    .literal(" (")
                    .literal(ec.message())
                    .literal(")")
                    .take();
        return false;
    }
    std::ifstream stream(fs_path, std::ios::binary);
    if (!stream) {
        error = TextBuilder().literal("cannot open file: ").literal(path).take();
        return false;
    }
    out.resize(static_cast<std::size_t>(size));
    if (size > 0) {
        stream.read(reinterpret_cast<char *>(out.data()), static_cast<std::streamsize>(size));
        if (stream.gcount() != static_cast<std::streamsize>(size)) {
            error = TextBuilder().literal("short read: ").literal(path).take();
            return false;
        }
    }
    return true;
}

mmdm::Vec3 to_vec3(const nanoem_f32_t *values) {
    mmdm::Vec3 v;
    if (values != nullptr) {
        v.x = values[0];
        v.y = values[1];
        v.z = values[2];
    }
    return v;
}

mmdm::Vec4 to_vec4(const nanoem_f32_t *values) {
    mmdm::Vec4 v;
    if (values != nullptr) {
        v.x = values[0];
        v.y = values[1];
        v.z = values[2];
        v.w = values[3];
    }
    return v;
}

}
}
