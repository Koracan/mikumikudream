#pragma once

#include <rhi/qrhi.h>

#include <memory>
#include <string>
#include <vector>

namespace mmdm {
namespace gui {

constexpr const char *kDefaultRhiName = "d3d11";

enum class RhiBackend { Direct3D11, Direct3D12, Metal, Vulkan, OpenGL, Null };

struct RhiRequest {
    bool explicit_request = false;
    std::string name = kDefaultRhiName;
    std::string source = "default (D3D11)";
    RhiBackend backend = RhiBackend::Direct3D11;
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
bool the_backend_this_run_asks_for(RhiRequest *request, std::string *failure);

const char *rhi_api_name(RhiBackend backend);
QRhi::Implementation rhi_implementation(RhiBackend backend);

std::string rhi_environment_error(RhiBackend requested);

std::string rhi_environment_report();

bool rhi_can_arrive();

std::string validate_rhi(QRhi *rhi, RhiBackend requested);

//   建一次设备并过完那几条判（环境、建出来的这一个是不是要的那一个、设备是不是软件光栅器）。失败时
//   *failure 是整句理由（可能不止一行），成功时交回一个建好的设备。
std::unique_ptr<QRhi> make_verified_rhi(const RhiRequest &request, std::string *failure);

std::string rhi_backend_name(QRhi *rhi);

//   哪一块适配器、哪一种设备：名字与那几格事实各只有一份拼法，adapter="名字" vendor=.. 那一行由它们拼。
std::string rhi_adapter_name(QRhi *rhi);
std::string rhi_device_facts(QRhi *rhi);
std::string rhi_adapter_line(QRhi *rhi);

std::string rhi_description(QRhi *rhi);

struct RhiProbeResult {
    bool ok = false;
    std::string line;
    std::string failure;
};
RhiProbeResult probe_rhi(const RhiRequest &request);

}
}
