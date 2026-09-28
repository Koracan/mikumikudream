// saba_dump：把 saba（MIT，MMD 求值参考实现）的逐帧骨骼世界矩阵 dump 成 JSONL，
// 与 mmdm 的 \`dump_bones --format json\` 同 schema（tests/test_04_eval.py 的独立 oracle 缝）。
//
// 契约（消费者是 tests/test_04_eval.py::saba_dump / compare_bone_dumps.py，见 .scratch/cli-bake-pipeline/plan.md §12）：
//
//   saba_dump --pmx <path> --vmd <path> --start <int> --end <int> --out <path> [--no-ik]
//
//   * 帧范围 start..end **含两端**；
//   * --no-ik：每帧求值后把**所有** IK 解算器强制 Enable(false)（纯 FK）。
//     为什么必须放在 Evaluate 之后：VMD 的 IK 开关轨道（VMDIKController::Evaluate）会在每帧覆盖
//     Enable 状态，只在启动时关一次会被动画重新打开（见 VMDAnimation.cpp:464-503）；
//   * 输出：每行 {"frame":N,"bone":"<PMX 日文原名>","idx":<骨序号>,"m":[16 个浮点]}。
//     m 是 **MMD 左手系**的行主序世界矩阵（平移在 3/7/11），与 mmdm dump_bones 同一布局；
//   * 骨名匹配按 PMX 原名（saba VMDAnimation.cpp:200 用 node->GetName() 建 map，节点名就是 PMX 原名）。
//
// 坐标系：saba 内部是右手系（逐层 InvZ），mmdm 是 MMD 左手系（ADR-0008）。
//   G_saba = D · G_mmd · D（D = diag(1,1,-1,1)）⇒ 输出前做 mm = D · G_saba · D 回到左手系。
//
// 物理：本工具**不接 Bullet**。saba_physics_stub.cpp 提供 MMDPhysics 的空实现，
// 于是「物理驱动的骨保持动画姿态」—— 与 mmdm 不给 --profile 时（NullPhysicsStepper）同语义，
// 这样两边比的才是 FK/IK 求值本身（saba 侧本来就是无物理替身，plan §17）。
#include <Saba/Base/UnicodeUtil.h>
#include <Saba/Model/MMD/MMDModel.h>
#include <Saba/Model/MMD/MMDNode.h>
#include <Saba/Model/MMD/PMXModel.h>
#include <Saba/Model/MMD/VMDAnimation.h>
#include <Saba/Model/MMD/VMDFile.h>

#include <glm/mat4x4.hpp>

#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <fstream>
#include <iostream>
#include <memory>
#include <set>
#include <string>
#include <vector>

#if defined(_WIN32)
#include <Windows.h>
#include <shellapi.h>
#endif

namespace {

const char* kUsage =
    "usage: saba_dump --pmx <model.pmx> --vmd <motion.vmd> --start <int> --end <int> --out <file.jsonl> [--no-ik]\n"
    "       (--vmd is optional: without it the rest pose is dumped)\n";

struct Options {
    std::string pmx;
    std::string vmd;
    std::string out;
    long long start = 0;
    long long end = 0;
    bool has_start = false;
    bool has_end = false;
    bool no_ik = false;
};

void Fail(const std::string& message) {
    std::cerr << "[FAIL] saba_dump: " << message << std::endl;
}

bool ParseInt(const std::string& text, long long& out) {
    if (text.empty()) return false;
    char* end = nullptr;
    const long long value = std::strtoll(text.c_str(), &end, 10);
    if (end == nullptr || *end != '\0') return false;
    out = value;
    return true;
}

bool ParseOptions(const std::vector<std::string>& args, Options& opts, std::string& error) {
    for (std::size_t i = 0; i < args.size(); i++) {
        const std::string& arg = args[i];
        const bool needs_value = (arg == "--pmx" || arg == "--vmd" || arg == "--out" ||
                                  arg == "--start" || arg == "--end");
        if (needs_value && i + 1 >= args.size()) {
            error = "option " + arg + " needs a value";
            return false;
        }
        if (arg == "--pmx") {
            opts.pmx = args[++i];
        } else if (arg == "--vmd") {
            opts.vmd = args[++i];
        } else if (arg == "--out") {
            opts.out = args[++i];
        } else if (arg == "--start") {
            if (!ParseInt(args[++i], opts.start)) {
                error = "--start expects an integer, got '" + args[i] + "'";
                return false;
            }
            opts.has_start = true;
        } else if (arg == "--end") {
            if (!ParseInt(args[++i], opts.end)) {
                error = "--end expects an integer, got '" + args[i] + "'";
                return false;
            }
            opts.has_end = true;
        } else if (arg == "--no-ik") {
            opts.no_ik = true;
        } else if (arg == "--help" || arg == "-h") {
            std::cout << kUsage;
            std::exit(0);
        } else {
            error = "unknown option '" + arg + "' (" + kUsage + ")";
            return false;
        }
    }
    if (opts.pmx.empty()) { error = "--pmx is required"; return false; }
    if (opts.out.empty()) { error = "--out is required"; return false; }
    if (!opts.has_start) opts.start = 0;
    if (!opts.has_end) opts.end = opts.start;
    if (opts.end < opts.start) {
        error = "--end (" + std::to_string(opts.end) + ") is before --start (" + std::to_string(opts.start) + ")";
        return false;
    }
    return true;
}

std::string DirName(const std::string& path) {
    const std::size_t pos = path.find_last_of("/\\");
    if (pos == std::string::npos) return std::string(".");
    if (pos == 0) return path.substr(0, 1);
    return path.substr(0, pos);
}

// 浮点格式与 mmdm 的 io/json_writer.cpp::number 一致（%.9g，非有限值写 0）：比较器按数值读，
// 但逐字节可读性/可 diff 性也照抄，便于两边 dump 直接对拍。
std::string JsonNumber(double value) {
    char buffer[64];
    std::snprintf(buffer, sizeof(buffer), "%.9g", value);
    return buffer;
}

std::string JsonQuote(const std::string& value) {
    std::string out = "\"";
    for (unsigned char c : value) {
        switch (c) {
            case '"': out += "\\\""; break;
            case '\\': out += "\\\\"; break;
            case '\b': out += "\\b"; break;
            case '\f': out += "\\f"; break;
            case '\n': out += "\\n"; break;
            case '\r': out += "\\r"; break;
            case '\t': out += "\\t"; break;
            default:
                if (c < 0x20) {
                    char buffer[8];
                    std::snprintf(buffer, sizeof(buffer), "\\u%04x", c);
                    out += buffer;
                } else {
                    out.push_back(static_cast<char>(c));
                }
                break;
        }
    }
    out += "\"";
    return out;
}

// G_saba（glm 列主序，右手系）-> MMD 左手系的行主序 16 元组（平移在 3/7/11）。
//   mm = D · G_saba · D，D = diag(1,1,-1,1) ⇒ 元素 (r,c) 取负当且仅当 (r==2) XOR (c==2)。
//   glm 的 m[col][row] = 数学元素 (row, col)。
void ToMmdRowMajor(const glm::mat4& g, double out[16]) {
    for (int r = 0; r < 4; r++) {
        for (int c = 0; c < 4; c++) {
            const double sign = ((r == 2) != (c == 2)) ? -1.0 : 1.0;
            out[r * 4 + c] = sign * static_cast<double>(g[c][r]);
        }
    }
}

}  // namespace

int main(int argc, char** argv) {
    std::vector<std::string> args;
#if defined(_WIN32)
    // argv 在 Windows 上是 ANSI 代码页；骨名/路径可能是 CP932/UTF-8，绕开代码页走宽字符。
    int wide_argc = 0;
    LPWSTR* wide_argv = ::CommandLineToArgvW(::GetCommandLineW(), &wide_argc);
    if (wide_argv == nullptr) {
        Fail("CommandLineToArgvW failed");
        return 2;
    }
    for (int i = 1; i < wide_argc; i++) {
        args.push_back(saba::ToUtf8String(std::wstring(wide_argv[i])));
    }
    ::LocalFree(wide_argv);
    (void)argc;
    (void)argv;
#else
    for (int i = 1; i < argc; i++) args.push_back(argv[i]);
#endif

    Options opts;
    std::string error;
    if (!ParseOptions(args, opts, error)) {
        Fail(error);
        return 2;
    }

    auto model = std::make_shared<saba::PMXModel>();
    if (!model->Load(opts.pmx, DirName(opts.pmx))) {
        Fail("failed to load PMX: " + opts.pmx);
        return 3;
    }
    model->InitializeAnimation();

    std::unique_ptr<saba::VMDAnimation> anim;
    std::size_t vmd_tracks = 0;   // 不重复的 VMD 骨名数
    std::size_t vmd_matched = 0;  // 其中能在 PMX 节点里按原名找到的数量
    std::size_t vmd_keys = 0;     // 键数（同一个骨名可能有多帧关键帧）
    if (!opts.vmd.empty()) {
        saba::VMDFile vmd;
        if (!saba::ReadVMDFile(&vmd, opts.vmd.c_str())) {
            Fail("failed to read VMD: " + opts.vmd);
            return 3;
        }
        anim = std::make_unique<saba::VMDAnimation>();
        if (!anim->Create(model)) {
            Fail("VMDAnimation::Create failed");
            return 3;
        }
        if (!anim->Add(vmd)) {
            Fail("VMDAnimation::Add failed");
            return 3;
        }
        // 命中统计（plan §12 的基线，**按不重复的骨名**：hutao + tok.vmd = 108/366，
        // tok-baked-hutao.vmd = 239/239）：轨道名按 PMX **原名**匹配，匹配不上的轨道会被静默丢弃
        // —— 必须被看见（plan §10.3：早期样机用英语名时这里会是 0/…）。
        std::set<std::string> names;
        for (const auto& motion : vmd.m_motions) {
            names.insert(motion.m_boneName.ToUtf8String());
        }
        vmd_tracks = names.size();
        for (const std::string& name : names) {
            if (model->GetNodeManager()->FindNodeIndex(name) != saba::MMDNodeManager::NPos) vmd_matched++;
        }
        vmd_keys = vmd.m_motions.size();
    }

    std::ofstream file(opts.out, std::ios::binary | std::ios::trunc);
    if (!file) {
        Fail("cannot open --out for writing: " + opts.out);
        return 4;
    }

    saba::MMDNodeManager* nodes = model->GetNodeManager();
    const std::size_t bone_count = nodes->GetNodeCount();
    const std::size_t frame_count = static_cast<std::size_t>(opts.end - opts.start + 1);
    if (anim) anim->SyncPhysics(0.0f);

    for (long long frame = opts.start; frame <= opts.end; frame++) {
        model->BeginAnimation();
        if (anim) anim->Evaluate(static_cast<float>(frame));
        if (opts.no_ik) {
            saba::MMDIKManager* ikMan = model->GetIKManager();
            for (std::size_t i = 0; i < ikMan->GetIKSolverCount(); i++) {
                ikMan->GetMMDIKSolver(i)->Enable(false);
            }
        }
        model->UpdateMorphAnimation();
        model->UpdateNodeAnimation(false);
        model->UpdatePhysicsAnimation(1.0f / 30.0f);  // 空实现：不推进物理（与 mmdm 的 NullPhysicsStepper 同语义）
        model->UpdateNodeAnimation(true);
        model->EndAnimation();

        for (std::size_t i = 0; i < bone_count; i++) {
            saba::MMDNode* node = nodes->GetMMDNode(i);
            double m[16];
            ToMmdRowMajor(node->GetGlobalTransform(), m);
            std::string line = "{\"frame\":";
            line += std::to_string(frame);
            line += ",\"bone\":";
            line += JsonQuote(node->GetName());
            line += ",\"idx\":";
            line += std::to_string(i);
            line += ",\"m\":[";
            for (int k = 0; k < 16; k++) {
                if (k != 0) line += ",";
                line += JsonNumber(m[k]);
            }
            line += "]}\n";
            file.write(line.data(), static_cast<std::streamsize>(line.size()));
        }
        if (!file) {
            Fail("write error on " + opts.out);
            return 4;
        }
    }
    file.close();
    if (!file) {
        Fail("write error on " + opts.out);
        return 4;
    }

    std::cout << "[INFO] saba_dump: bones=" << bone_count
              << " frames=" << frame_count
              << " samples=" << (bone_count * frame_count)
              << " ik_solvers=" << model->GetIKManager()->GetIKSolverCount()
              << " no_ik=" << (opts.no_ik ? 1 : 0);
    if (!opts.vmd.empty()) {
        std::cout << " vmd_matched_bones=" << vmd_matched << "/" << vmd_tracks
                  << " vmd_bone_keys=" << vmd_keys;
    }
    std::cout << std::endl;
    std::cout << "[OK] wrote " << (bone_count * frame_count) << " samples to " << opts.out << std::endl;
    return 0;
}
