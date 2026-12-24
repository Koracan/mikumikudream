#pragma once

#ifndef NOMINMAX
#define NOMINMAX
import mmdm.types;
#endif
#ifndef WIN32_LEAN_AND_MEAN
#define WIN32_LEAN_AND_MEAN
#endif

#include <nanoem/nanoem.h>

#include "core/model_asset.h"

#include <cstdint>
#include <string>
#include <vector>

extern "C" nanoem_unicode_string_factory_t *nanoemUnicodeStringFactoryCreateEXT(nanoem_status_t *status);
extern "C" void nanoemUnicodeStringFactoryDestroyEXT(nanoem_unicode_string_factory_t *factory);

namespace mmdm {
namespace nanoem_support {

class Factory {
  public:
    Factory();
    ~Factory();
    Factory(const Factory &) = delete;
    Factory &operator=(const Factory &) = delete;
    nanoem_unicode_string_factory_t *get() const { return factory_; }
    bool ok() const { return factory_ != nullptr; }
    const std::string &error() const { return error_; }

  private:
    nanoem_unicode_string_factory_t *factory_ = nullptr;
    std::string error_;
};

class Buffer {
  public:
    Buffer(const std::uint8_t *data, std::size_t size);
    ~Buffer();
    Buffer(const Buffer &) = delete;
    Buffer &operator=(const Buffer &) = delete;
    nanoem_buffer_t *get() const { return buffer_; }
    bool ok() const { return buffer_ != nullptr; }
    const std::string &error() const { return error_; }
    std::size_t offset() const;
    std::size_t length() const;

  private:
    nanoem_buffer_t *buffer_ = nullptr;
    std::string error_;
};

class Model {
  public:
    explicit Model(nanoem_unicode_string_factory_t *factory);
    ~Model();
    Model(const Model &) = delete;
    Model &operator=(const Model &) = delete;
    nanoem_model_t *get() const { return model_; }
    bool ok() const { return model_ != nullptr; }

  private:
    nanoem_model_t *model_ = nullptr;
};

class Motion {
  public:
    explicit Motion(nanoem_unicode_string_factory_t *factory);
    ~Motion();
    Motion(const Motion &) = delete;
    Motion &operator=(const Motion &) = delete;
    nanoem_motion_t *get() const { return motion_; }
    bool ok() const { return motion_ != nullptr; }

  private:
    nanoem_motion_t *motion_ = nullptr;
};

std::string to_utf8(nanoem_unicode_string_factory_t *factory, const nanoem_unicode_string_t *string);

std::string status_text(nanoem_status_t status);

bool read_binary_file(const std::string &path, std::vector<std::uint8_t> &out, std::string &error);

mmdm::Vec3 to_vec3(const nanoem_f32_t *values);
mmdm::Vec4 to_vec4(const nanoem_f32_t *values);

}
}
