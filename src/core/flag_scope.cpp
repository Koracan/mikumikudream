#include "core/flag_scope.h"

#include "core/switch.h"

#include <cstddef>
#include <string>
#include <vector>

namespace mmdm {
namespace {

enum Mode : unsigned {
    kManifest = 1u << 0,
    kVerify = 1u << 1,
    kCompose = 1u << 2,
    kArtifacts = 1u << 3,
    kWriteManifest = 1u << 4,
};

struct FlagScope {
    const char* name;
    unsigned modes;
    const char* need;
};

const FlagScope kReportFlags[] = {
    {"manifest", kManifest, ""},
    {"verify", kVerify, ""},
    {"compose", kCompose, ""},
    {"artifacts", kArtifacts, ""},
    {"write-manifest", kWriteManifest, ""},
    {"format", kManifest | kVerify | kCompose | kArtifacts | kWriteManifest, ""},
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

bool has_value(const Params& params, const char* key) {
    const auto it = params.find(key);
    return it != params.end() && !it->second.empty();
}

// 写错那一段文本该由算子自己报（"--physics expects on/off"），本表不抢。本表只问"这一条**开关**
// 参数被点成 off 了吗"，而"哪些字算 off"由那个类型说（core/switch.h 那张表）—— 这里不抄第二份名单：
// 抄一份就会漂，漂的后果是这条拒绝漏掉一个拼法，于是 `--physics <那个拼法> --substeps …` 会过闸、
// 按 physics off 一路跑完，而 --substeps 只改记账、改不了任何一帧的结果（它被静默丢掉了 —— 这条拒绝
// 存在的理由正是这个）。表里多一个拼法（或改一个），必须**经同一处**到达这里。
// 读不出来的文本（含"这一格没点名"的那个字）不是 off：那不是这条规则要拒的组合。
bool is_explicitly_off(const std::string& text) {
    Switch value = Switch::On;
    return parse_switch(text, &value) && value == Switch::Off;
}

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

//   report 只有无头那一半，路径永远是 Execute：这里不按路径分岔（参数不取名 = 明确"用不到"）。
std::string report_flag_scope_error(const Params& params, const ExecutionPath) {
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
            // 参数表里声明了、审计表里没有：宁可拒绝也不要猜。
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


//   bake 只有无头那一半：同上。
std::string bake_flag_scope_error(const Params& params, const ExecutionPath) {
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
    // ③ --preroll 与 --physics off 同时给：预滚是物理初始化的过程，没有 stepper 就没有世界可种，
    //    它一步都不会跑 —— 那个数只会进记账，改不了任何一帧的结果。
    if (has_value(params, "preroll") && physics_off) {
        ignored.push_back("--preroll (it needs --physics on: with --physics off no stepper is supplied, so the "
                          "pre-roll is never replayed and the flag only changes the recorded inputs)");
        if (!advice.empty()) advice += " ";
        advice += "Drop --preroll, or turn --physics on.";
    }
    // ④ --gravity 与 --physics off 同时给：没有 stepper 就没有世界可种，重力改不了任何一帧的结果
    //    —— 它只会进记账（manifest 的 physics_inputs），和 --substeps / --preroll 同一个形状。
    if (has_value(params, "gravity") && physics_off) {
        ignored.push_back("--gravity (it needs --physics on: with --physics off no stepper is supplied, so no "
                          "world is built and the flag only changes the recorded inputs)");
        if (!advice.empty()) advice += " ";
        advice += "Drop --gravity, or turn --physics on.";
    }
    return scope_refusal("bake", ignored, advice);
}

std::string dump_bones_flag_scope_error(const Params& params, const ExecutionPath path) {
    //   这一条说的是**无头那一跑**：不给 --profile 就走 NullPhysicsStepper，"逐帧写出来那一份"与
    //   不给 --substeps 逐位相同。交互那条路根本不逐帧走动作、也不读 profile，它对这几个参数有
    //   自己的具名拒绝（说清"那几条是另一条路的选择"、"一个字节都没写"）⇒ 在这里答"没问题"，
    //   让那条路自己那一句来得更准。
    if (path != ExecutionPath::Execute) return {};
    std::vector<std::string> ignored;
    // 不给 --profile 就走 NullPhysicsStepper：substeps 只会出现在那条"物理没推进"的 WARN 文字里，
    // dump 出来的逐帧矩阵与不给 --substeps 逐位相同。
    if (has_value(params, "substeps") && !has_value(params, "profile")) {
        ignored.push_back("--substeps (it needs --profile <name|path>: without a profile dump_bones supplies no "
                          "PhysicsStepper, so no substep is ever taken and the dumped samples are byte-identical "
                          "to a run without --substeps)");
    }
    return scope_refusal("dump_bones", ignored, "Add --profile <name|path>, or drop --substeps.");
}

//   physics_probe 只有无头那一半：同上。
std::string physics_probe_flag_scope_error(const Params& params, const ExecutionPath) {
    std::vector<std::string> ignored;
    // --instance_transform **不在**下面任何一张"被丢弃"名单里：它在合成场景与 PMX 场景里
    // 都真的生效（它在两条分支合流之后解析），所以给它是被履行的，不是被静默忽略的。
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
