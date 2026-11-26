#include "gpu_render/viewport_rhi.h"
#include "core/env.h"
#include "core/text_builder.h"

#include <algorithm>
#include <cctype>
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
    const char *value = mmdm::environment(name);
    return value == nullptr ? std::string() : std::string(value);
}

bool env_present(const char *name) { return mmdm::environment(name) != nullptr; }

void env_field(TextBuilder &line, const char *name) {
    line.literal("env.").literal(name).literal("=");
    if (!env_present(name)) {
        line.literal("<unset>");
        return;
    }
    std::string value = env_value(name);
    bool quote = value.empty();
    for (char c : value) {
        if (c == ' ' || c == '"' || c == '\t')
            quote = true;
    }
    if (value.empty())
        value = "<empty>";
    if (!quote) {
        line.literal(value);
        return;
    }
    line.literal("\"");
    for (char c : value)
        line.push(c == '"' ? '\'' : c);
    line.literal("\"");
}

//  The driver ids are quoted in hex because that is how the vendor publishes them; a decimal figure after the
//  sentence's own "0x" would be a different number, so this is the one place that spells digits in base sixteen.
TextBuilder &a_hex_field(TextBuilder &line, unsigned long long value) {
    static constexpr char kHexDigits[] = "0123456789abcdef";
    char digits[16];
    std::size_t at = sizeof(digits);
    do {
        digits[--at] = kHexDigits[value & 0xFULL];
        value >>= 4ULL;
    } while (value != 0ULL);
    return line.append(digits + at, sizeof(digits) - at);
}

const char *const kSoftwareNamePatterns[] = {"warp", "basic render", "software", "llvmpipe", "swiftshader", "lavapipe"};

bool looks_like_software(const std::string &device_name_lower) {
    for (const char *pattern : kSoftwareNamePatterns) {
        if (device_name_lower.find(pattern) != std::string::npos)
            return true;
    }
    return false;
}

const char *device_type_name(QRhiDriverInfo::DeviceType type) {
    switch (type) {
    case QRhiDriverInfo::UnknownDevice:
        return "unknown";
    case QRhiDriverInfo::IntegratedDevice:
        return "integrated";
    case QRhiDriverInfo::DiscreteDevice:
        return "discrete";
    case QRhiDriverInfo::ExternalDevice:
        return "external";
    case QRhiDriverInfo::VirtualDevice:
        return "virtual";
    case QRhiDriverInfo::CpuDevice:
        return "cpu-software";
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

}

RhiBackend rhi_api_for_name(const std::string &name) {
    if (name == "d3d11")
        return RhiBackend::Direct3D11;
    if (name == "d3d12")
        return RhiBackend::Direct3D12;
    if (name == "metal")
        return RhiBackend::Metal;
    if (name == "vulkan")
        return RhiBackend::Vulkan;
    if (name == "opengl")
        return RhiBackend::OpenGL;
    if (name == "null")
        return RhiBackend::Null;
    return kDefaultRhi;
}

const char *rhi_api_name(RhiBackend backend) {
    switch (backend) {
    case RhiBackend::Direct3D11:
        return "d3d11";
    case RhiBackend::Direct3D12:
        return "d3d12";
    case RhiBackend::Metal:
        return "metal";
    case RhiBackend::Vulkan:
        return "vulkan";
    case RhiBackend::OpenGL:
        return "opengl";
    case RhiBackend::Null:
        return "null";
    }
    return "unknown";
}

QRhi::Implementation rhi_implementation(RhiBackend backend) {
    switch (backend) {
    case RhiBackend::Direct3D11:
        return QRhi::D3D11;
    case RhiBackend::Direct3D12:
        return QRhi::D3D12;
    case RhiBackend::Metal:
        return QRhi::Metal;
    case RhiBackend::Vulkan:
        return QRhi::Vulkan;
    case RhiBackend::OpenGL:
        return QRhi::OpenGLES2;
    case RhiBackend::Null:
        return QRhi::Null;
    }
    return QRhi::Null;
}

namespace {

const std::vector<std::string> &accepted_rhi_names() {
    static const std::vector<std::string> names = {
        rhi_api_name(RhiBackend::Direct3D11), rhi_api_name(RhiBackend::Direct3D12), rhi_api_name(RhiBackend::Metal),
        rhi_api_name(RhiBackend::Vulkan),     rhi_api_name(RhiBackend::OpenGL),     rhi_api_name(RhiBackend::Null)};
    return names;
}

}

bool rhi_request_from_name(const std::string &name, const std::string &source, RhiRequest *out, std::string *error) {
    const std::string wanted = lower(name);
    for (const std::string &accepted : accepted_rhi_names()) {
        if (wanted == accepted) {
            out->explicit_request = true;
            out->name = accepted;
            out->source = source;
            out->backend = rhi_api_for_name(accepted);
            return true;
        }
    }
    TextBuilder why;
    why.literal("[FAIL] viewport: ")
        .literal(source)
        .literal(" gave the backend name '")
        .literal(name)
        .literal("', which is not recognised (accepted:");
    for (const std::string &accepted : accepted_rhi_names())
        why.literal(" / ").literal(accepted);
    why.literal("). No guessing: a mistyped name must NOT silently degrade to the default backend.");
    *error = why.take();
    return false;
}

RhiArgs resolve_rhi_request(const std::string &cli_name, bool cli_given, const std::string &env_name, bool env_given) {
    RhiArgs args;
    RhiRequest env_request;
    if (env_given) {
        if (!rhi_request_from_name(env_name, "$MMDM_RHI_BACKEND (the explicit entry point for tests / counter-proofs)",
                                   &env_request, &args.error)) {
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
        args.error = TextBuilder()
                         .literal("[FAIL] viewport: --rhi ")
                         .literal(cli_name)
                         .literal(" and $MMDM_RHI_BACKEND ")
                         .literal(env_name)
                         .literal(" ask for TWO different backends: which of these two sources wins would be a guess, "
                                  "so execution is refused. Keep only one (--rhi is the command line one; "
                                  "$MMDM_RHI_BACKEND is only used by tests / counter-proofs).")
                         .take();
        return args;
    }
    if (cli_given) {
        args.request = cli_request;
    } else if (env_given) {
        args.request = env_request;
    }
    return args;
}

bool backend_this_run_asks_for(RhiRequest *request, std::string *failure) {
    const char *from_env = mmdm::environment("MMDM_RHI_BACKEND");
    const std::string name = from_env == nullptr ? std::string() : std::string(from_env);
    const RhiArgs resolved = resolve_rhi_request(std::string(), false, name, from_env != nullptr);
    if (!resolved.ok) {
        *failure = resolved.error;
        return false;
    }
    *request = resolved.request;
    if (from_env != nullptr)
        request->explicit_request = true;
    return true;
}

bool rhi_environment_error(TextBuilder &line, RhiBackend requested) {
    const std::string want = rhi_api_name(requested);
    if (env_present("QT_WIDGETS_RHI_BACKEND")) {
        const std::string value = lower(env_value("QT_WIDGETS_RHI_BACKEND"));
        const bool known = value == "d3d11" || value == "d3d" || value == "d3d12" || value == "metal" ||
                           value == "opengl" || value == "gl" || value == "vulkan";
        const std::string value_name = value == "d3d"  ? std::string("d3d11")
                                       : value == "gl" ? std::string("opengl")
                                                       : value;
        if (!known) {
            line.literal("[FAIL] viewport: the environment variable QT_WIDGETS_RHI_BACKEND='")
                .literal(value)
                .literal("' is not a name Qt knows (d3d11/d3d/d3d12/metal/opengl/gl/vulkan): Qt SILENTLY IGNORES it "
                         "and keeps the default backend => which backend it really is cannot be judged, so execution "
                         "is refused (the consequence: the viewport may run on a backend you cannot see).");
            return true;
        }
        if (value_name != want) {
            line.literal("[FAIL] viewport: the environment variable QT_WIDGETS_RHI_BACKEND='")
                .literal(value)
                .literal("' switches the composition backend of the top-level window to '")
                .literal(value_name)
                .literal("', while the viewport requires '")
                .literal(want)
                .literal(
                    "' (the environment variable takes precedence over the api declared by the widget: checkForceRhi "
                    "in qbackingstorerhisupport.cpp). Execution refused: the viewport never pretends success on "
                    "ANOTHER backend.");
            return true;
        }
    }
    if (env_present("QSG_RHI_PREFER_SOFTWARE_RENDERER")) {
        const std::string value = env_value("QSG_RHI_PREFER_SOFTWARE_RENDERER");
        long numeric = std::strtol(value.empty() ? "0" : value.c_str(), nullptr, 10);
        if (numeric != 0) {
            line.literal("[FAIL] viewport: the environment variable QSG_RHI_PREFER_SOFTWARE_RENDERER='")
                .literal(value)
                .literal("' asks for a SOFTWARE RASTERISER (QRhi::PreferSoftwareRenderer => the WARP device of "
                         "D3D11). The viewport requires a real GPU device (the ticket: no silent fallback to the "
                         "software rasteriser). Execution refused.");
            return true;
        }
    }
    return false;
}

void rhi_environment_report(TextBuilder &line) {
    static const char *const names[] = {"QT_WIDGETS_RHI_BACKEND", "QT_WIDGETS_RHI",  "QSG_RHI_PREFER_SOFTWARE_RENDERER",
                                        "QT_D3D_ADAPTER_INDEX",   "QSG_RHI_BACKEND", "QT_RHI_BACKEND"};
    for (const char *name : names) {
        if (line.value().size() != 0)
            line.literal(" ");
        env_field(line, name);
    }
}

std::string rhi_backend_name(QRhi *rhi) {
    if (rhi == nullptr || rhi->backendName() == nullptr)
        return "?";
    return rhi->backendName();
}

std::string rhi_adapter_name(QRhi *rhi) {
    if (rhi == nullptr)
        return "none";
    return quoted_device_name(rhi->driverInfo().deviceName);
}

void rhi_device_facts(TextBuilder &line, QRhi *rhi) {
    if (rhi == nullptr) {
        line.literal("type=unknown");
        return;
    }
    const QRhiDriverInfo info = rhi->driverInfo();
    line.literal("vendor=0x");
    a_hex_field(line, static_cast<unsigned long long>(info.vendorId));
    line.literal(" device=0x");
    a_hex_field(line, static_cast<unsigned long long>(info.deviceId));
    line.literal(" type=").literal(device_type_name(info.deviceType));
}

void rhi_adapter_line(TextBuilder &line, QRhi *rhi) {
    line.literal("adapter=\"").literal(rhi_adapter_name(rhi)).literal("\" ");
    rhi_device_facts(line, rhi);
}

void rhi_description(TextBuilder &line, QRhi *rhi) {
    if (rhi == nullptr) {
        line.literal("backend=null adapter=none");
        return;
    }
    line.literal("backend=").literal(rhi_backend_name(rhi)).literal(" ");
    rhi_adapter_line(line, rhi);
}

bool validate_rhi(TextBuilder &line, QRhi *rhi, RhiBackend requested) {
    const std::string want = rhi_api_name(requested);
    if (rhi == nullptr) {
        line.literal("[FAIL] viewport: the requested backend '")
            .literal(want)
            .literal("', but NOT ONE RHI came up (rhi() == nullptr). Possible causes: the platform plugin has no "
                     "RhiBasedRendering capability of the platform plugin, the requested backend does not exist in "
                     "this build, or device creation failed (when Qt cannot create D3D11 it falls back to the software "
                     "rasteriser BY ITSELF, and that too must be stopped by this line). Refused: without an available "
                     "GPU backend the viewport may not pretend to be drawing.");
        return true;
    }
    if (rhi->backend() != rhi_implementation(requested)) {
        line.literal("[FAIL] viewport: the backend verdict failed: requested '")
            .literal(want)
            .literal("', actually got '")
            .literal(rhi->backendName() != nullptr ? rhi->backendName() : "?")
            .literal("' (");
        rhi_description(line, rhi);
        line.literal("'). Refused: the viewport never pretends success on another backend.");
        return true;
    }
    const QRhiDriverInfo info = rhi->driverInfo();
    const std::string device_name = quoted_device_name(info.deviceName);
    if (info.deviceType == QRhiDriverInfo::CpuDevice || looks_like_software(lower(device_name))) {
        line.literal("[FAIL] viewport: the backend name is right ('")
            .literal(want)
            .literal("'), but the DEVICE is a software rasteriser: adapter=\"")
            .literal(device_name)
            .literal("\" vendor=0x");
        a_hex_field(line, static_cast<unsigned long long>(info.vendorId));
        line.literal(" device=0x");
        a_hex_field(line, static_cast<unsigned long long>(info.deviceId));
        line.literal(" type=")
            .literal(device_type_name(info.deviceType))
            .literal(". Refused (the ticket: no silent fallback to the software rasteriser; WARP/Basic Render Driver "
                     "are CPU devices). For a real GPU: do not set QSG_RHI_PREFER_SOFTWARE_RENDERER, and do not let "
                     "D3D11 device creation fail.");
        return true;
    }
    return false;
}

std::unique_ptr<QRhi> make_verified_rhi(const RhiRequest &request, std::string *failure) {
    TextBuilder why;
    if (rhi_environment_error(why, request.backend))
        why.literal("\n");

    QRhi::Flags flags;
    if (env_present("QSG_RHI_PREFER_SOFTWARE_RENDERER") &&
        std::strtol(env_value("QSG_RHI_PREFER_SOFTWARE_RENDERER").c_str(), nullptr, 10) != 0) {
        flags |= QRhi::PreferSoftwareRenderer;
    }

    const QRhi::Implementation impl = rhi_implementation(request.backend);
    QRhiNullInitParams null_params;
#ifdef Q_OS_WIN
    QRhiD3D11InitParams d3d11_params;
    QRhiD3D12InitParams d3d12_params;
#endif
#if QT_CONFIG(vulkan)
    QRhiVulkanInitParams vulkan_params;
#endif
    QRhiInitParams *params = nullptr;
    std::string unavailable;

    switch (impl) {
#ifdef Q_OS_WIN
    case QRhi::D3D11:
        params = &d3d11_params;
        break;
    case QRhi::D3D12:
        params = &d3d12_params;
        break;
#else
    case QRhi::D3D11:
    case QRhi::D3D12:
        unavailable = request.name;
        break;
#endif
    case QRhi::Null:
        params = &null_params;
        break;
#if QT_CONFIG(vulkan)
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
        why.literal("[FAIL] viewport: the backend '")
            .literal(request.name)
            .literal("' (")
            .literal(request.source)
            .literal(") cannot be created in this build / on this machine: ")
            .literal(unavailable)
            .literal(" (the headless probe builds InitParams only for the backends this build has: D3D11/D3D12 on "
                     "Windows, Metal on the Apple platforms, Null everywhere and Vulkan everywhere, because the Vulkan "
                     "headers are vendored into this repository rather than looked for on the machine). That does not "
                     "mean usable: what the viewport requires is exactly the backend that was requested.");
    } else {
        rhi.reset(QRhi::create(impl, params, flags));
        if (!rhi) {
            why.literal("[FAIL] viewport: the requested backend '")
                .literal(request.name)
                .literal("', QRhi::create() returned nullptr (this machine / this build cannot create that backend). "
                         "Refused: switching quietly to another backend is not allowed.");
        }
    }

    if (rhi && validate_rhi(why, rhi.get(), request.backend))
        why.literal("\n");

    if (!why.value().empty())
        *failure = why.take();
    return failure->empty() ? std::move(rhi) : nullptr;
}

RhiProbeResult probe_rhi(const RhiRequest &request) {
    RhiProbeResult result;
    std::string failure;
    const std::unique_ptr<QRhi> rhi = make_verified_rhi(request, &failure);
    if (!rhi) {
        result.ok = false;
        result.failure = failure;
        return result;
    }
    result.ok = true;
    TextBuilder line;
    line.literal("[OK] gui rhi probe: requested=").literal(request.name).literal(" rhi=created ");
    rhi_description(line, rhi.get());
    line.literal(" ");
    rhi_environment_report(line);
    result.line = line.take();
    return result;
}

}
}
