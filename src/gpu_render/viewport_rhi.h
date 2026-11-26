#pragma once

#include "core/text_builder.h"

#include <rhi/qrhi.h>

#include <memory>
#include <string>
#include <vector>

namespace mmdm {
namespace gui {

enum class RhiBackend { Direct3D11, Direct3D12, Metal, Vulkan, OpenGL, Null };

//   The one default, decided by the platform this build is for: a run that names no backend must still be able to
//   draw, and the shader packs carry SPIR-V and Direct3D 11 only. The window's scene graph backend and the offscreen
//   device are the same default, so both arms of one run agree.
#if defined(Q_OS_WIN)
constexpr RhiBackend kDefaultRhi = RhiBackend::Direct3D11;
constexpr const char *kDefaultRhiName = "d3d11";
constexpr const char *kDefaultRhiLabel = "D3D11";
#else
constexpr RhiBackend kDefaultRhi = RhiBackend::Vulkan;
constexpr const char *kDefaultRhiName = "vulkan";
constexpr const char *kDefaultRhiLabel = "Vulkan";
#endif

struct RhiRequest {
    bool explicit_request = false;
    std::string name = kDefaultRhiName;
    std::string source = TextBuilder().literal("default (").literal(kDefaultRhiLabel).literal(")").take();
    RhiBackend backend = kDefaultRhi;
};

bool rhi_request_from_name(const std::string &name, const std::string &source, RhiRequest *out, std::string *error);

struct RhiArgs {
    bool ok = true;
    RhiRequest request;
    std::string error;
};
RhiArgs resolve_rhi_request(const std::string &cli_name, bool cli_given, const std::string &env_name, bool env_given);

//   Which graphics backend this run asks for: the environment variable is the one entry the pictures have (the frames
//   and the batches alike read it here). False with *failure filled = that request cannot be honoured as it stands.
bool backend_this_run_asks_for(RhiRequest *request, std::string *failure);

const char *rhi_api_name(RhiBackend backend);
QRhi::Implementation rhi_implementation(RhiBackend backend);

bool rhi_environment_error(TextBuilder &line, RhiBackend requested);

void rhi_environment_report(TextBuilder &line);

bool validate_rhi(TextBuilder &line, QRhi *rhi, RhiBackend requested);

//   建一次设备并过完那几条判（环境、建出来的这一个是不是要的那一个、设备是不是软件光栅器）。失败时
//   *failure 是整句理由（可能不止一行），成功时交回一个建好的设备。
std::unique_ptr<QRhi> make_verified_rhi(const RhiRequest &request, std::string *failure);

std::string rhi_backend_name(QRhi *rhi);

//   哪一块适配器、哪一种设备：名字与那几格事实各只有一份拼法，adapter="名字" vendor=.. 那一行由它们拼。
std::string rhi_adapter_name(QRhi *rhi);
void rhi_device_facts(TextBuilder &line, QRhi *rhi);
void rhi_adapter_line(TextBuilder &line, QRhi *rhi);

void rhi_description(TextBuilder &line, QRhi *rhi);

struct RhiProbeResult {
    bool ok = false;
    std::string line;
    std::string failure;
};
RhiProbeResult probe_rhi(const RhiRequest &request);

}
}
