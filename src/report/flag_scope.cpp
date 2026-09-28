// report 的 flag 适用域表 + 一行报错（票 23）。表怎么来的见 flag_scope.h 与票面的审计表。
#include "report/flag_scope.h"

#include <cstddef>
#include <string>
#include <vector>

namespace mmdm {
namespace {

// 参数模式（与算子自己的"exactly one of"列表一一对应；位掩码互斥）。
enum Mode : unsigned {
    kManifest = 1u << 0,
    kVerify = 1u << 1,
    kCompose = 1u << 2,
    kArtifacts = 1u << 3,
    kWriteManifest = 1u << 4,
};

// 一个 flag 只在它那一位模式里才会被真的读走；其他模式下给了就是"被静默丢弃"。
//   modes —— 生效的模式集合；
//   need  —— 生效还需要什么（写进报错文本）。不需要额外条件的写 ""。
struct FlagScope {
    const char* name;
    unsigned modes;
    const char* need;
};

// 票 23 的审计表（report 的全部参数逐个过了一遍）。这里的每一行都对应票面上的一个结论。
const FlagScope kReportFlags[] = {
    // 模式选择器本身：5 个模式各读各的。
    {"manifest", kManifest, ""},
    {"verify", kVerify, ""},
    {"compose", kCompose, ""},
    {"artifacts", kArtifacts, ""},
    {"write-manifest", kWriteManifest, ""},
    // 每个模式都渲染 --format（text/json）。
    {"format", kManifest | kVerify | kCompose | kArtifacts | kWriteManifest, ""},
    // 只在某几个模式里被读走的东西。
    {"from", kCompose, "--compose needs it to know which upstream manifests to merge"},
    {"inputs", kCompose | kWriteManifest, "only those two modes record artifact entries"},
    {"outputs", kCompose | kWriteManifest, "only those two modes record artifact entries"},
    {"operators", kCompose | kWriteManifest, "only those two modes record the operator list"},
    {"stamp", kCompose | kArtifacts | kWriteManifest, "only those three modes write a manifest or a report"},
    {"model", kArtifacts, "H1 needs the PMX (bone hierarchy + rigid bodies), and H1 is only computed there"},
    {"samples", kArtifacts,
     "H1 replays the baked VMD by default; --samples only swaps in a dump_bones JSONL, which only --artifacts does"},
    {"output", kArtifacts, "only --artifacts writes the machine-readable report"},
    {"h2", kArtifacts, "it is the H2 input of the report that --artifacts computes"},
    {"require-h2", kArtifacts, "it only gates the exit code of the H1/H2 report"},
    {"h1-mode", kArtifacts,
     "H1 is only computed under --artifacts <manifest.json>, and --h1-mode is that computation's applicability "
     "switch; add --artifacts <manifest.json> or drop --h1-mode"},
    {"velocity-limit", kArtifacts, "it is an H1 threshold, so it needs --artifacts <manifest.json>"},
    {"converge-limit", kArtifacts, "it is an H1 threshold, so it needs --artifacts <manifest.json>"},
    {"displacement-limit", kArtifacts, "it is an H1 threshold, so it needs --artifacts <manifest.json>"},
    {"penetration-limit", kArtifacts, "it is an H1 threshold, so it needs --artifacts <manifest.json>"},
    {"penetration-tolerance", kArtifacts, "it is an H1 threshold, so it needs --artifacts <manifest.json>"},
    {"persistent-frames", kArtifacts, "it is an H1 threshold, so it needs --artifacts <manifest.json>"},
    {"absolute-speed", kArtifacts, "it changes how H1 judges the tail, so it needs --artifacts <manifest.json>"},
    {"start", kArtifacts | kWriteManifest,
     "it is the H1 frame range (--artifacts) or the manifest timeline (--write-manifest)"},
    {"end", kArtifacts | kWriteManifest,
     "it is the H1 frame range (--artifacts) or the manifest timeline (--write-manifest)"},
    {"profile", kWriteManifest,
     "only --write-manifest records the profile name/version/sha256; baking is the bake operator's job"},
    {"profile-name", kWriteManifest, "only --write-manifest records it"},
    {"profile-version", kWriteManifest, "only --write-manifest records it"},
    {"substeps", kWriteManifest, "only --write-manifest records it"},
    {"gravity", kWriteManifest, "only --write-manifest records it"},
    {"fps", kWriteManifest, "only --write-manifest records the timeline"},
};

const FlagScope* find_flag(const std::string& name) {
    for (const FlagScope& scope : kReportFlags) {
        if (name == scope.name) return &scope;
    }
    return nullptr;
}

// 与算子自己的 has() 同义：键在、值非空。
bool has_value(const Params& params, const char* key) {
    const auto it = params.find(key);
    return it != params.end() && !it->second.empty();
}

std::string mode_invocation(unsigned mode) {
    switch (mode) {
        case kManifest: return "report --manifest <manifest.json>";
        case kVerify: return "report --verify <manifest.json>";
        case kCompose: return "report --compose <out.json>";
        case kArtifacts: return "report --artifacts <manifest.json>";
        case kWriteManifest: return "report --write-manifest <out.json>";
        default: break;
    }
    return "report";
}

std::string modes_text(unsigned modes) {
    static const unsigned kOrder[] = {kManifest, kVerify, kCompose, kArtifacts, kWriteManifest};
    std::string out;
    for (unsigned mode : kOrder) {
        if ((modes & mode) == 0) continue;
        if (!out.empty()) out += " / ";
        out += mode_invocation(mode);
    }
    return out;
}

bool is_mode_selector(const std::string& name) {
    return name == "manifest" || name == "verify" || name == "compose" || name == "artifacts" ||
           name == "write-manifest";
}

}  // namespace

std::string report_flag_scope_error(const Params& params) {
    unsigned mode = 0;
    if (has_value(params, "manifest")) mode |= kManifest;
    if (has_value(params, "verify")) mode |= kVerify;
    if (has_value(params, "compose")) mode |= kCompose;
    if (has_value(params, "artifacts")) mode |= kArtifacts;
    if (has_value(params, "write-manifest")) mode |= kWriteManifest;
    if (mode == 0 || (mode & (mode - 1)) != 0) return {};   // 0/多个模式：算子自己报"exactly one of"

    std::vector<std::string> ignored;
    for (const auto& kv : params) {   // std::map：顺序稳定，报错文本可断言
        if (is_mode_selector(kv.first)) continue;
        if (kv.second.empty()) {
            // 给了 flag 但值是空的（例如 shell 里展开了一个未定义的变量）：算子会把空值当"没给"，
            // 于是这条 flag 又被静默丢弃 —— 同样拒绝。
            ignored.push_back("--" + kv.first + " (given with an empty value, so it would have no effect)");
            continue;
        }
        const FlagScope* scope = find_flag(kv.first);
        if (scope == nullptr) {
            // 参数表里声明了、审计表里没有：宁可拒绝也不要猜（新 flag 必须先在票 23 的表里落一行）。
            ignored.push_back("--" + kv.first + " (internal error: this flag has no entry in ticket 23's scope table)");
            continue;
        }
        if ((scope->modes & mode) != 0) continue;   // 这次真的会被用上
        std::string text = "--" + std::string(scope->name) + " (only honored by " + modes_text(scope->modes);
        if (scope->need != nullptr && *scope->need != '\0') text += "; " + std::string(scope->need);
        text += ")";
        ignored.push_back(text);
    }
    if (ignored.empty()) return {};

    std::string message = mode_invocation(mode) +
                          ": refusing to run because these flags would have no effect here, and the green exit code "
                          "would then be read as a verdict that was never judged: ";
    for (std::size_t i = 0; i < ignored.size(); ++i) {
        if (i != 0) message += "; ";
        message += ignored[i];
    }
    message += ". Pass the entry point that honors them, or drop the flag(s). The CLI exits 2: rc is the judgement, "
               "not 'the run finished'.";
    return message;
}

}  // namespace mmdm
