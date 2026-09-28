// 算子的 flag 适用域表 + 一行报错（票 23 建表，票 29 扩表，票 06 从 src/report 搬到 src/core）。
// 表怎么来的、为什么放在 mmdm_core，见 core/flag_scope.h 的文件头。
#include "core/flag_scope.h"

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

// 与 bake 的 parse_switch 同一组字面量，但只判"确定是 off"。值非法（"--physics maybe"）时不判：
// 那条信息该由算子自己报（"--physics expects on/off"），本表不抢。
bool is_explicitly_off(const std::string& text) {
    return text == "0" || text == "off" || text == "false" || text == "no";
}

// 票 23/29 共用的一行拒绝文本：先点名每个被忽略的 flag 与它需要什么，再说怎么改，最后钉住 rc 的语义。
std::string scope_refusal(const std::string& invocation, const std::vector<std::string>& ignored,
                          const std::string& advice) {
    if (ignored.empty()) return {};
    std::string message = invocation +
                          ": refusing to run because these flags would have no effect here, and the green exit "
                          "code would then be read as a verdict that was never judged: ";
    for (std::size_t i = 0; i < ignored.size(); ++i) {
        if (i != 0) message += "; ";
        message += ignored[i];
    }
    message += ". " + advice + " The CLI exits 2: rc is the judgement, not 'the run finished'.";
    return message;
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
    return scope_refusal(mode_invocation(mode), ignored,
                         "Pass the entry point that honors them, or drop the flag(s).");
}

// ---- 票 29：票 23 审计表里留给 owner 的越界项 ----

std::string bake_flag_scope_error(const Params& params) {
    std::vector<std::string> ignored;
    std::string advice;
    // ① --output 与 --output-dir 同时给：算子是"output-dir 优先，否则退回 output"，两个都给它就静默丢掉
    //    --output（实测：--output 指的目录连建都不建，rc=0）。别名与本体指向两个不同的目的地，
    //    没有可辩护的优先级，所以拒绝而不是自己挑一个。
    if (has_value(params, "output") && has_value(params, "output-dir")) {
        ignored.push_back("--output and --output-dir were both given: bake takes exactly one output destination, "
                          "and there is no defensible winner between two different ones (the old behaviour picked "
                          "--output-dir and never created --output's directory)");
        advice = "Give exactly one of --output / --output-dir.";
    }
    // ② --substeps 与 --physics off 同时给：没有 stepper 就一步都不走，--substeps 只改记账（manifest 与日志里的
    //    计数器），改不了任何一帧的结果。实测：physics OFF 那一行打印 "N substep(s), 0 step(s)"。
    const bool physics_off = has_value(params, "physics") && is_explicitly_off(params.at("physics"));
    if (has_value(params, "substeps") && physics_off) {
        ignored.push_back("--substeps (it needs --physics on: with --physics off no stepper is supplied, so not a "
                          "single substep is taken and the flag only changes the recorded counters)");
        if (!advice.empty()) advice += " ";
        advice += "Drop --substeps, or turn --physics on.";
    }
    return scope_refusal("bake", ignored, advice);
}

std::string dump_bones_flag_scope_error(const Params& params) {
    std::vector<std::string> ignored;
    // 不给 --profile 就走 NullPhysicsStepper：substeps 只会出现在那条"物理没推进"的 WARN 文字里，
    // dump 出来的逐帧矩阵与不给 --substeps 逐位相同（票 29 复测：cmp 两份 JSONL -> identical）。
    if (has_value(params, "substeps") && !has_value(params, "profile")) {
        ignored.push_back("--substeps (it needs --profile <name|path>: without a profile dump_bones supplies no "
                          "PhysicsStepper, so no substep is ever taken and the dumped samples are byte-identical "
                          "to a run without --substeps)");
    }
    return scope_refusal("dump_bones", ignored, "Add --profile <name|path>, or drop --substeps.");
}

std::string physics_probe_flag_scope_error(const Params& params) {
    std::vector<std::string> ignored;
    // 票 05 新加的 --instance_transform **不在**下面任何一张"被丢弃"名单里：它在合成场景与 PMX 场景里
    // 都真的生效（票 05 把它放在两条分支合流之后解析），所以给它是被履行的，不是被静默忽略的。
    if (has_value(params, "synthetic")) {
        // --synthetic 从内置场景表建场景，PMX 那条分支根本不会走：--model/--model2/--model2_offset 全被丢掉。
        for (const char* flag : {"model", "model2", "model2_offset"}) {
            if (!has_value(params, flag)) continue;
            ignored.push_back("--" + std::string(flag) +
                              " (--synthetic <scene> builds a built-in scene, so no PMX file is opened at all and "
                              "this flag is dropped)");
        }
    } else if (has_value(params, "instances")) {
        // --instances 只在合成场景里裁剪实例表：model 模式下每个 PMX 恰好一个实例，K 没有意义。
        ignored.push_back("--instances (synthetic scenes only: with --model/--model2 every PMX is exactly one "
                          "instance, so K cannot change anything)");
    }
    return scope_refusal("physics_probe", ignored,
                         "Use the combination that honors the flag(s), or drop them: --synthetic <scene> [--instances K]"
                         " on one side, --model/--model2/--model2_offset on the other.");
}

// ---- 唯一一条"点名的 WARN"（票 29 的决定 + 证据在 core/flag_scope.h 的文件头/注释里）----
// 票 06 之前它是头里的 inline 函数（当时 mmdm_operators 不能反向依赖 mmdm_report）；现在表住在 mmdm_core，
// mmdm_operators 公开链接它，于是这里就是普通的 .cpp 定义 —— 实现仍然只有一份，_文本逐字未变_。
std::string physics_selftest_profile_warning(const Params& params) {
    const auto it = params.find("profile");
    if (it == params.end()) return {};
    const std::string& requested = it->second;
    if (requested.empty()) {
        return "--profile was given with an empty value, so it has NO effect on physics_selftest: this operator "
               "always runs the compiled-in builtin-mmd recipe";
    }
    std::string text = "--profile '" + requested +
                       "' has NO effect on physics_selftest: this operator always runs the compiled-in "
                       "builtin-mmd recipe (it never loads a profile file), so the result is the same as without "
                       "the flag";
    if (requested != "builtin-mmd" && requested != "builtin" && requested != "stable") {
        // 既有测试断言这两段子串（tests/test_01_cli.py:121-122），别改词。
        text += "; unknown profile '" + requested + "': falling back to the builtin default "
                "(named profiles arrive with ticket 05)";
    }
    return text;
}

}  // namespace mmdm
