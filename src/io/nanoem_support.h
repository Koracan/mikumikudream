// nanoem（MIT，vendored）的 C 对象的 RAII 包装与转换辅助（票 03）。
//
// 这是本仓库里**唯一**直接 #include <nanoem/nanoem.h> 的地方；内部场景模型（src/core）不引用 nanoem，
// 这样票 04/05/06/07 不必认识 nanoem（读侧是唯一的接缝，ADR-0002）。
#pragma once

#ifndef NOMINMAX
#define NOMINMAX          // nanoem.h 在 _WIN32 下会 #include <windows.h>
#endif
#ifndef WIN32_LEAN_AND_MEAN
#define WIN32_LEAN_AND_MEAN
#endif

#include <nanoem/nanoem.h>

#include "core/scene.h"   // Vec3 / Vec4（nanoem 的 f32 数组 → 场景模型的量）

#include <cstdint>
#include <string>
#include <vector>

// nanoem 的 Win32 转换工厂（ext/mbwc.c:344）**没有随库头文件声明**（ADR-0002 修订记的接口疣之一，
// nanoem.h 只在文档注释里提到它），所以调用方自己 extern。它把 CP932 / UTF-8 / UTF-16 的转换接到
// Win32 的 WideCharToMultiByte / MultiByteToWideChar 上 —— 读 PMX 名与 VMD 的 CP932 骨名都靠它。
extern "C" nanoem_unicode_string_factory_t* nanoemUnicodeStringFactoryCreateEXT(nanoem_status_t* status);
extern "C" void nanoemUnicodeStringFactoryDestroyEXT(nanoem_unicode_string_factory_t* factory);

namespace mmdm {
namespace nanoem_support {

// 工厂：RAII。用 EXT（Win32）版本，不用默认的 nanoemUnicodeStringFactoryCreate ——
// 默认版本装的是「按字节原样拷贝」的假转换器，读 UTF-16/CP932 的名字会得到乱码。
class Factory {
public:
    Factory();
    ~Factory();
    Factory(const Factory&) = delete;
    Factory& operator=(const Factory&) = delete;
    nanoem_unicode_string_factory_t* get() const { return factory_; }
    bool ok() const { return factory_ != nullptr; }
    const std::string& error() const { return error_; }

private:
    nanoem_unicode_string_factory_t* factory_ = nullptr;
    std::string error_;
};

// buffer / model / motion：RAII，都是 nanoem 的不透明对象。
class Buffer {
public:
    // 注意：buffer **不拷贝** data，data 必须活到 buffer 销毁为止（nanoem.h:2988 附近）。
    Buffer(const std::uint8_t* data, std::size_t size);
    ~Buffer();
    Buffer(const Buffer&) = delete;
    Buffer& operator=(const Buffer&) = delete;
    nanoem_buffer_t* get() const { return buffer_; }
    bool ok() const { return buffer_ != nullptr; }
    const std::string& error() const { return error_; }
    std::size_t offset() const;
    std::size_t length() const;

private:
    nanoem_buffer_t* buffer_ = nullptr;
    std::string error_;
};

class Model {
public:
    explicit Model(nanoem_unicode_string_factory_t* factory);
    ~Model();
    Model(const Model&) = delete;
    Model& operator=(const Model&) = delete;
    nanoem_model_t* get() const { return model_; }
    bool ok() const { return model_ != nullptr; }

private:
    nanoem_model_t* model_ = nullptr;
};

class Motion {
public:
    explicit Motion(nanoem_unicode_string_factory_t* factory);
    ~Motion();
    Motion(const Motion&) = delete;
    Motion& operator=(const Motion&) = delete;
    nanoem_motion_t* get() const { return motion_; }
    bool ok() const { return motion_ != nullptr; }

private:
    nanoem_motion_t* motion_ = nullptr;
};

// nanoem 的不透明字符串 → 内部 UTF-8 字符串（失败返回空串）。
std::string to_utf8(nanoem_unicode_string_factory_t* factory, const nanoem_unicode_string_t* string);

// nanoem 的 status 码 → 人能读的一句话（含常量名，方便对照 nanoem.h）。
std::string status_text(nanoem_status_t status);

// 整文件读进来（二进制）。路径按 UTF-8 处理，非 ASCII 路径在 Windows 上也能开。
bool read_binary_file(const std::string& path, std::vector<std::uint8_t>& out, std::string& error);

// float[3] / float[4] / u32 数组的安全读取（nanoem 的空指针 getter 一律返回 NULL）。
mmdm::Vec3 to_vec3(const nanoem_f32_t* values);
mmdm::Vec4 to_vec4(const nanoem_f32_t* values);

}  // namespace nanoem_support
}  // namespace mmdm
