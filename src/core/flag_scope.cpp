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
    const char *name;
    unsigned modes;
    const char *need;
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

const FlagScope *find_flag(const std::string &name) {
    for (const FlagScope &scope : kReportFlags) {
        if (name == scope.name)
            return &scope;
    }
    return nullptr;
}

bool has_value(const Params &params, const char *key) {
    const auto it = params.find(key);
    return it != params.end() && !it->second.empty();
}

bool is_explicitly_off(const std::string &text) {
    Switch value = Switch::On;
    return parse_switch(text, &value) && value == Switch::Off;
}

std::string scope_refusal(const std::string &invocation, const std::vector<std::string> &ignored,
                          const std::string &advice) {
    if (ignored.empty())
        return {};
    std::string message = invocation +
                          ": refusing to run because these flags would have no effect here, and the green exit "
                          "code would then be read as a verdict that was never judged: ";
    for (std::size_t i = 0; i < ignored.size(); ++i) {
        if (i != 0)
            message += "; ";
        message += ignored[i];
    }
    message += ". " + advice + " The CLI exits 2: rc is the judgement, not 'the run finished'.";
    return message;
}

std::string mode_invocation(unsigned mode) {
    switch (mode) {
    case kManifest:
        return "report --manifest <manifest.json>";
    case kVerify:
        return "report --verify <manifest.json>";
    case kCompose:
        return "report --compose <out.json>";
    case kArtifacts:
        return "report --artifacts <manifest.json>";
    case kWriteManifest:
        return "report --write-manifest <out.json>";
    default:
        break;
    }
    return "report";
}

std::string modes_text(unsigned modes) {
    static const unsigned kOrder[] = {kManifest, kVerify, kCompose, kArtifacts, kWriteManifest};
    std::string out;
    for (unsigned mode : kOrder) {
        if ((modes & mode) == 0)
            continue;
        if (!out.empty())
            out += " / ";
        out += mode_invocation(mode);
    }
    return out;
}

bool is_mode_selector(const std::string &name) {
    return name == "manifest" || name == "verify" || name == "compose" || name == "artifacts" ||
           name == "write-manifest";
}

}

std::string report_flag_scope_error(const Params &params, const Way) {
    unsigned mode = 0;
    if (has_value(params, "manifest"))
        mode |= kManifest;
    if (has_value(params, "verify"))
        mode |= kVerify;
    if (has_value(params, "compose"))
        mode |= kCompose;
    if (has_value(params, "artifacts"))
        mode |= kArtifacts;
    if (has_value(params, "write-manifest"))
        mode |= kWriteManifest;
    if (mode == 0 || (mode & (mode - 1)) != 0)
        return {};

    std::vector<std::string> ignored;
    for (const auto &kv : params) {
        if (is_mode_selector(kv.first))
            continue;
        if (kv.second.empty()) {
            ignored.push_back("--" + kv.first + " (given with an empty value, so it would have no effect)");
            continue;
        }
        const FlagScope *scope = find_flag(kv.first);
        if (scope == nullptr) {
            ignored.push_back("--" + kv.first + " (internal error: this flag has no entry in ticket 23's scope table)");
            continue;
        }
        if ((scope->modes & mode) != 0)
            continue;
        std::string text = "--" + std::string(scope->name) + " (only honored by " + modes_text(scope->modes);
        if (scope->need != nullptr && *scope->need != '\0')
            text += "; " + std::string(scope->need);
        text += ")";
        ignored.push_back(text);
    }
    return scope_refusal(mode_invocation(mode), ignored, "Pass the entry point that honors them, or drop the flag(s).");
}

std::string bake_flag_scope_error(const Params &params, const Way) {
    std::vector<std::string> ignored;
    std::string advice;
    if (has_value(params, "output") && has_value(params, "output-dir")) {
        ignored.push_back("--output and --output-dir were both given: bake takes exactly one output destination, "
                          "and there is no defensible winner between two different ones (the old behaviour picked "
                          "--output-dir and never created --output's directory)");
        advice = "Give exactly one of --output / --output-dir.";
    }
    const bool physics_off = has_value(params, "physics") && is_explicitly_off(params.at("physics"));
    if (has_value(params, "substeps") && physics_off) {
        ignored.push_back("--substeps (it needs --physics on: with --physics off no stepper is supplied, so not a "
                          "single substep is taken and the flag only changes the recorded counters)");
        if (!advice.empty())
            advice += " ";
        advice += "Drop --substeps, or turn --physics on.";
    }
    if (has_value(params, "preroll") && physics_off) {
        ignored.push_back("--preroll (it needs --physics on: with --physics off no stepper is supplied, so the "
                          "pre-roll is never replayed and the flag only changes the recorded inputs)");
        if (!advice.empty())
            advice += " ";
        advice += "Drop --preroll, or turn --physics on.";
    }
    if (has_value(params, "gravity") && physics_off) {
        ignored.push_back("--gravity (it needs --physics on: with --physics off no stepper is supplied, so no "
                          "world is built and the flag only changes the recorded inputs)");
        if (!advice.empty())
            advice += " ";
        advice += "Drop --gravity, or turn --physics on.";
    }
    return scope_refusal("bake", ignored, advice);
}

std::string dump_bones_flag_scope_error(const Params &params, const Way way) {
    if (way != Way::Execute)
        return {};
    std::vector<std::string> ignored;
    if (has_value(params, "substeps") && !has_value(params, "profile")) {
        ignored.push_back("--substeps (it needs --profile <name|path>: without a profile dump_bones supplies no "
                          "PhysicsStepper, so no substep is ever taken and the dumped samples are byte-identical "
                          "to a run without --substeps)");
    }
    return scope_refusal("dump_bones", ignored, "Add --profile <name|path>, or drop --substeps.");
}

std::string physics_probe_flag_scope_error(const Params &params, const Way) {
    std::vector<std::string> ignored;
    if (has_value(params, "synthetic")) {
        for (const char *flag : {"model", "model2", "model2_offset"}) {
            if (!has_value(params, flag))
                continue;
            ignored.push_back("--" + std::string(flag) +
                              " (--synthetic <scene> builds a built-in scene, so no PMX file is opened at all and "
                              "this flag is dropped)");
        }
    } else if (has_value(params, "instances")) {
        ignored.push_back("--instances (synthetic scenes only: with --model/--model2 every PMX is exactly one "
                          "instance, so K cannot change anything)");
    }
    return scope_refusal(
        "physics_probe", ignored,
        "Use the combination that honors the flag(s), or drop them: --synthetic <scene> [--instances K]"
        " on one side, --model/--model2/--model2_offset on the other.");
}

std::string physics_selftest_profile_warning(const Params &params) {
    const auto it = params.find("profile");
    if (it == params.end())
        return {};
    const std::string &requested = it->second;
    if (requested.empty()) {
        return "--profile was given with an empty value, so it has NO effect on physics_selftest: this operator "
               "always runs the compiled-in builtin-mmd recipe";
    }
    std::string text = "--profile '" + requested +
                       "' has NO effect on physics_selftest: this operator always runs the compiled-in "
                       "builtin-mmd recipe (it never loads a profile file), so the result is the same as without "
                       "the flag";
    if (requested != "builtin-mmd" && requested != "builtin" && requested != "stable") {
        text += "; unknown profile '" + requested +
                "': falling back to the builtin default "
                "(named profiles arrive with ticket 05)";
    }
    return text;
}

}
