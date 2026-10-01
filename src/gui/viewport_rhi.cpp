#include "gui/viewport_rhi.h"

#include <algorithm>
#include <cctype>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <memory>

namespace mmdm {
namespace gui {
namespace {

std::string lower(std::string text) {
    for (char &c : text) {
        c = static_cast<char>(std::tolower(static_cast<unsigned char>(c)));
    }
    return text;
}

std::string env_value(const char *name) {
    const char *value = std::getenv(name);
    return value == nullptr ? std::string() : std::string(value);
}

bool env_present(const char *name) { return std::getenv(name) != nullptr; }

std::string env_field(const char *name) {
    if (!env_present(name)) return std::string("env.") + name + "=<unset>";
    std::string value = env_value(name);
    bool quote = value.empty();
    for (char c : value) {
        if (c == ' ' || c == '"' || c == '\t') quote = true;
    }
    if (value.empty()) value = "<empty>";
    if (!quote) return std::string("env.") + name + "=" + value;
    std::string safe;
    for (char c : value) safe.push_back(c == '"' ? '\'' : c);
    return std::string("env.") + name + "=\"" + safe + "\"";
}

const char *const kSoftwareNamePatterns[] = {"warp", "basic render", "software", "llvmpipe",
                                             "swiftshader", "lavapipe"};

bool looks_like_software(const std::string &device_name_lower) {
    for (const char *pattern : kSoftwareNamePatterns) {
        if (device_name_lower.find(pattern) != std::string::npos) return true;
    }
    return false;
}

const char *device_type_name(QRhiDriverInfo::DeviceType type) {
    switch (type) {
    case QRhiDriverInfo::UnknownDevice: return "unknown";
    case QRhiDriverInfo::IntegratedDevice: return "integrated";
    case QRhiDriverInfo::DiscreteDevice: return "discrete";
    case QRhiDriverInfo::ExternalDevice: return "external";
    case QRhiDriverInfo::VirtualDevice: return "virtual";
    case QRhiDriverInfo::CpuDevice: return "cpu-software";
    }
    return "unknown";
}

std::string quoted_device_name(const QByteArray &raw) {
    std::string out;
    for (char c : raw) {
        if (c == '"' || c == '\\') {
            out.push_back('\'');
        } else if (static_cast<unsigned char>(c) < 0x20) {
            out.push_back('?');
        } else {
            out.push_back(c);
        }
    }
    return out;
}

}  // namespace

const std::vector<std::string> &rhi_names() {
    static const std::vector<std::string> names = {"d3d11", "d3d12", "metal", "vulkan", "opengl",
                                                   "null"};
    return names;
}

QRhiWidget::Api rhi_api_for_name(const std::string &name) {
    if (name == "d3d11") return QRhiWidget::Api::Direct3D11;
    if (name == "d3d12") return QRhiWidget::Api::Direct3D12;
    if (name == "metal") return QRhiWidget::Api::Metal;
    if (name == "vulkan") return QRhiWidget::Api::Vulkan;
    if (name == "opengl") return QRhiWidget::Api::OpenGL;
    if (name == "null") return QRhiWidget::Api::Null;
    return QRhiWidget::Api::Direct3D11;   // 调用方先查 rhi_request_from_name()，这里只是兜底
}

const char *rhi_api_name(QRhiWidget::Api api) {
    switch (api) {
    case QRhiWidget::Api::Direct3D11: return "d3d11";
    case QRhiWidget::Api::Direct3D12: return "d3d12";
    case QRhiWidget::Api::Metal: return "metal";
    case QRhiWidget::Api::Vulkan: return "vulkan";
    case QRhiWidget::Api::OpenGL: return "opengl";
    case QRhiWidget::Api::Null: return "null";
    }
    return "unknown";
}

QRhi::Implementation rhi_implementation(QRhiWidget::Api api) {
    switch (api) {
    case QRhiWidget::Api::Direct3D11: return QRhi::D3D11;
    case QRhiWidget::Api::Direct3D12: return QRhi::D3D12;
    case QRhiWidget::Api::Metal: return QRhi::Metal;
    case QRhiWidget::Api::Vulkan: return QRhi::Vulkan;
    case QRhiWidget::Api::OpenGL: return QRhi::OpenGLES2;
    case QRhiWidget::Api::Null: return QRhi::Null;
    }
    return QRhi::Null;
}

bool rhi_request_from_name(const std::string &name, const std::string &source, RhiRequest *out,
                           std::string *error) {
    const std::string wanted = lower(name);
    for (const std::string &accepted : rhi_names()) {
        if (wanted == accepted) {
            out->explicit_request = true;
            out->name = accepted;
            out->source = source;
            out->api = rhi_api_for_name(accepted);
            return true;
        }
    }
    std::string list;
    for (const std::string &accepted : rhi_names()) {
        if (!list.empty()) list += " / ";
        list += accepted;
    }
    *error = "[FAIL] viewport: " + source + " 给了后端名 '" + name +
             "'，但认不出来（接受：" + list +
             "）。不猜：写错的名字**不许**静默退化成默认后端。";
    return false;
}

RhiArgs resolve_rhi_request(const std::string &cli_name, bool cli_given, const std::string &env_name,
                           bool env_given) {
    RhiArgs args;
    RhiRequest env_request;
    if (env_given) {
        if (!rhi_request_from_name(env_name, "$MMDM_RHI_BACKEND（测试/反证的显式入口）", &env_request,
                                   &args.error)) {
            args.ok = false;
            return args;
        }
    }
    RhiRequest cli_request;
    if (cli_given) {
        if (!rhi_request_from_name(cli_name, "--rhi", &cli_request, &args.error)) {
            args.ok = false;
            return args;
        }
    }
    if (cli_given && env_given && lower(cli_name) != lower(env_name)) {
        args.ok = false;
        args.error = "[FAIL] viewport: --rhi " + cli_name + " 与 $MMDM_RHI_BACKEND " + env_name +
                     " 要的是**两个**不同的后端：这两个来源谁优先都是猜，所以拒绝执行。"
                     "只留一个（--rhi 是命令行的那个，$MMDM_RHI_BACKEND 只在测试/反证里用）。";
        return args;
    }
    if (cli_given) {
        args.request = cli_request;
    } else if (env_given) {
        args.request = env_request;
    }
    return args;
}

std::string rhi_environment_error(QRhiWidget::Api requested) {
    const std::string want = rhi_api_name(requested);
    if (env_present("QT_WIDGETS_RHI_BACKEND")) {
        const std::string value = lower(env_value("QT_WIDGETS_RHI_BACKEND"));
        const bool known = value == "d3d11" || value == "d3d" || value == "d3d12" ||
                           value == "metal" || value == "opengl" || value == "gl" ||
                           value == "vulkan";
        const std::string value_name = value == "d3d" ? std::string("d3d11")
                                      : value == "gl" ? std::string("opengl")
                                                      : value;
        if (!known) {
            return "[FAIL] viewport: 环境变量 QT_WIDGETS_RHI_BACKEND='" + value +
                   "' 不是 Qt 认的名字（认 d3d11/d3d/d3d12/metal/opengl/gl/vulkan）：Qt 会**静默忽略**"
                   "它并保留默认后端 ⇒ 后端到底是谁不可判，拒绝执行（后果：视口可能在你看不见的后端上跑）。";
        }
        if (value_name != want) {
            return "[FAIL] viewport: 环境变量 QT_WIDGETS_RHI_BACKEND='" + value +
                   "' 会把顶层窗口的合成后端换成 '" + value_name +
                   "'，而视口要求 '" + want +
                   "'（Qt 的环境变量优先于控件声明的 api：qbackingstorerhisupport.cpp 的 checkForceRhi）。"
                   "拒绝执行：视口绝不在**别的**后端上假装成功。";
        }
    }
    if (env_present("QSG_RHI_PREFER_SOFTWARE_RENDERER")) {
        const std::string value = env_value("QSG_RHI_PREFER_SOFTWARE_RENDERER");
        long numeric = std::strtol(value.empty() ? "0" : value.c_str(), nullptr, 10);
        if (numeric != 0) {
            return "[FAIL] viewport: 环境变量 QSG_RHI_PREFER_SOFTWARE_RENDERER='" + value +
                   "' 请求**软件光栅**（QRhi::PreferSoftwareRenderer ⇒ D3D11 的 WARP 设备）。"
                   "视口要求真 GPU 设备（票面：不许静默退回软件光栅）。拒绝执行。";
        }
    }
    return std::string();
}

std::string rhi_environment_report() {
    static const char *const names[] = {"QT_WIDGETS_RHI_BACKEND",
                                        "QT_WIDGETS_RHI",
                                        "QSG_RHI_PREFER_SOFTWARE_RENDERER",
                                        "QT_D3D_ADAPTER_INDEX",
                                        "QSG_RHI_BACKEND",
                                        "QT_RHI_BACKEND"};
    std::string out;
    for (const char *name : names) {
        if (!out.empty()) out += " ";
        out += env_field(name);
    }
    return out;
}

std::string rhi_description(QRhi *rhi) {
    if (rhi == nullptr) return "backend=null adapter=none";
    const QRhiDriverInfo info = rhi->driverInfo();
    char buffer[512];
    std::snprintf(buffer, sizeof(buffer), "backend=%s adapter=\"%s\" vendor=0x%llx device=0x%llx type=%s",
                  rhi->backendName() != nullptr ? rhi->backendName() : "?",
                  quoted_device_name(info.deviceName).c_str(),
                  static_cast<unsigned long long>(info.vendorId),
                  static_cast<unsigned long long>(info.deviceId), device_type_name(info.deviceType));
    return buffer;
}

std::string validate_rhi(QRhi *rhi, QRhiWidget::Api requested) {
    const std::string want = rhi_api_name(requested);
    if (rhi == nullptr) {
        return "[FAIL] viewport: 请求后端 '" + want +
               "'，但**一个 RHI 都没建起来**（rhi() == nullptr）。可能的来源：平台插件没有 "
               "RhiBasedRendering 能力（offscreen 就是这种）、请求的后端在本构建里不存在、"
               "或设备创建失败（Qt 在 D3D11 建不出来时**自己**会退回软件光栅，那条也应被这一行拦住）。"
               "拒绝：视口没有可用的 GPU 后端就不许假装在画。";
    }
    if (rhi->backend() != rhi_implementation(requested)) {
        return "[FAIL] viewport: 后端判定失败：请求 '" + want + "'，实际拿到 '" +
               std::string(rhi->backendName() != nullptr ? rhi->backendName() : "?") + "'（" +
               rhi_description(rhi) + "）。拒绝：视口绝不在别的后端上假装成功。";
    }
    const QRhiDriverInfo info = rhi->driverInfo();
    const std::string device_name = quoted_device_name(info.deviceName);
    if (info.deviceType == QRhiDriverInfo::CpuDevice ||
        looks_like_software(lower(device_name))) {
        return "[FAIL] viewport: 后端名字对（'" + want +
               "'），但**设备是软件光栅**：adapter=\"" + device_name + "\" vendor=0x" +
               std::to_string(static_cast<unsigned long long>(info.vendorId)) + " device=0x" +
               std::to_string(static_cast<unsigned long long>(info.deviceId)) + " type=" +
               device_type_name(info.deviceType) +
               "。拒绝（票面：不许静默退回软件光栅；WARP/Basic Render Driver 是 CPU 设备）。"
               "想要真 GPU：别设 QSG_RHI_PREFER_SOFTWARE_RENDERER，也别让 D3D11 创建失败。";
    }
    return std::string();
}

RhiProbeResult probe_rhi(const RhiRequest &request) {
    RhiProbeResult result;
    std::string failure;

    const std::string env_error = rhi_environment_error(request.api);
    if (!env_error.empty()) failure += env_error + "\n";

    QRhi::Flags flags;
    if (env_present("QSG_RHI_PREFER_SOFTWARE_RENDERER") &&
        std::strtol(env_value("QSG_RHI_PREFER_SOFTWARE_RENDERER").c_str(), nullptr, 10) != 0) {
        flags |= QRhi::PreferSoftwareRenderer;
    }

    const QRhi::Implementation impl = rhi_implementation(request.api);
    QRhiD3D11InitParams d3d11_params;
    QRhiD3D12InitParams d3d12_params;
    QRhiNullInitParams null_params;
#if QT_CONFIG(vulkan) && __has_include(<vulkan/vulkan.h>)
    QRhiVulkanInitParams vulkan_params;   // inst 留空 ⇒ Qt 退回 QVulkanDefaultInstance
#endif
    QRhiInitParams *params = nullptr;
    std::string unavailable;

    switch (impl) {
    case QRhi::D3D11:
        params = &d3d11_params;
        break;
    case QRhi::D3D12:
        params = &d3d12_params;
        break;
    case QRhi::Null:
        params = &null_params;
        break;
#if QT_CONFIG(vulkan) && __has_include(<vulkan/vulkan.h>)
    case QRhi::Vulkan:
        params = &vulkan_params;
        break;
#endif
    case QRhi::Metal:
#if defined(Q_OS_WIN)
        params = nullptr;
#else
        unavailable = "Metal";
#endif
        break;
    case QRhi::OpenGLES2:
        unavailable = "OpenGLES2";
        break;
    default:
        unavailable = request.name;
        break;
    }

    std::unique_ptr<QRhi> rhi;
    if (!unavailable.empty()) {
        failure += "[FAIL] viewport: --rhi " + request.name + " 的后端在本构建/本机下**建不出来**：" +
                   unavailable +
                   "（无头探针只为 D3D11/D3D12/Null 构造 InitParams；本机 Qt 的 "
                   "config_qtbase.summary 里 Metal=no，且没有 <vulkan/vulkan.h>）。"
                   "这不是「能用」：视口要求的就是请求的那个后端。";
    } else {
        rhi.reset(QRhi::create(impl, params, flags));
        if (!rhi) {
            failure += "[FAIL] viewport: 请求后端 '" + request.name +
                       "'，QRhi::create() 返回 nullptr（本机/本构建建不出这个后端）。"
                       "拒绝：不许悄悄改用别的后端。";
        }
    }

    if (rhi) {
        const std::string device_error = validate_rhi(rhi.get(), request.api);
        if (!device_error.empty()) failure += device_error + "\n";
    }

    if (!failure.empty()) {
        result.ok = false;
        result.failure = failure;
        return result;
    }
    result.ok = true;
    result.line = std::string("[OK] gui rhi probe: requested=") + request.name +
                  " rhi=created " + rhi_description(rhi.get()) + " " + rhi_environment_report();
    return result;
}

}  // namespace gui
}  // namespace mmdm
