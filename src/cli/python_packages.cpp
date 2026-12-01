#include "cli/python_packages.h"

#include "core/app_paths.h"
#include "core/child_process.h"
#include "core/env.h"
#include "core/log_line.h"
#include "core/path_text.h"
#include "core/text_builder.h"
#include "operators/answer.h"
#include "runtime/data_dirs.h"
#include "runtime/runtime_home.h"

#include <algorithm>
#include <cctype>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <filesystem>
#include <fstream>
#include <string>
#include <vector>

namespace mmdm {
namespace cli {

namespace {

const char *const kRequirementsName = "requirements.txt";
const char *const kStagingName = "packages.staging";
const char *const kReplacedName = "packages.old";
const char *const kProbeName = "probe.py";
const char *const kProbeTag = "[PACKAGES] ";
const char *const kPipPythonVariable = "MMDM_PIP_PYTHON";

//   老 pip 不认 --target 与 --platform / --abi 这套组合，那就不是「装进这个解释器」，而是装进它自己。
const long long kMinimumPipMajor = 23;

void say(const std::string &line) {
    std::printf("%s\n", line.c_str());
    std::fflush(stdout);
}

int fail(const std::string &why) {
    std::fprintf(stderr, "%s\n", mmdm::log_line(mmdm::LogLevel::Fail, why).c_str());
    std::fflush(stderr);
    return operators::kRefused;
}

void warn(const std::string &why) {
    std::fprintf(stderr, "%s\n", mmdm::log_line(mmdm::LogLevel::Warn, why).c_str());
    std::fflush(stderr);
}

std::string joined(const std::string &dir, const std::string &name) {
    if (dir.empty())
        return name;
    if (name.empty())
        return dir;
    const char last = dir.back();
    if (last == '/' || last == static_cast<char>(0x5C))
        return TextBuilder().literal(dir).literal(name).take();
    return TextBuilder().literal(dir).literal("/").literal(name).take();
}

std::string lowered(std::string text) {
    for (char &one : text)
        one = static_cast<char>(std::tolower(static_cast<unsigned char>(one)));
    return text;
}

//   pip 认名字不分大小写，'-' 与 '_' 是同一个字；这里照它认，所以 remove numpy 找得到那行写成 NumPy 的需求。
std::string compared_name(const std::string &name) {
    std::string out = lowered(name);
    for (char &one : out) {
        if (one == '_')
            one = '-';
    }
    return out;
}

//   一条需求自己的名字是它开头那一截：numpy==2.5.5 与 numpy[dev]>=2 与 numpy 是同一个名字。
std::string name_of_requirement(const std::string &requirement) {
    std::size_t at = 0;
    while (at < requirement.size()) {
        const unsigned char one = static_cast<unsigned char>(requirement[at]);
        if (std::isalnum(one) == 0 && one != '-' && one != '_' && one != '.')
            break;
        ++at;
    }
    return requirement.substr(0, at);
}

std::vector<std::string> read_requirements(const std::string &path) {
    std::vector<std::string> requirements;
    std::ifstream input(path.c_str(), std::ios::binary);
    std::string line;
    while (std::getline(input, line)) {
        if (!line.empty() && line.back() == '\r')
            line.pop_back();
        const std::size_t first = line.find_first_not_of(" \t");
        if (first == std::string::npos || line[first] == '#')
            continue;
        requirements.push_back(line.substr(first));
    }
    return requirements;
}

std::string requirements_text(const std::vector<std::string> &requirements) {
    TextBuilder out;
    for (const std::string &requirement : requirements)
        out.literal(requirement).push('\n');
    return out.take();
}

bool write_text(const std::string &path, const std::string &text, std::string *problem) {
    std::ofstream out(from_utf8(path), std::ios::binary | std::ios::trunc);
    if (out) {
        out.write(text.data(), static_cast<std::streamsize>(text.size()));
        out.close();
    }
    if (!out)
        return refuse(problem, TextBuilder().literal("cannot write ").literal(path));
    return true;
}

bool remove_tree(const std::string &path) {
    if (path.empty())
        return true;
    std::error_code ec;
    std::filesystem::remove_all(from_utf8(path), ec);
    return !ec;
}

bool move_path(const std::string &from, const std::string &to, std::string *problem) {
    std::error_code ec;
    std::filesystem::rename(from_utf8(from), from_utf8(to), ec);
    if (ec) {
        return refuse(problem, TextBuilder()
                                   .literal("cannot move ")
                                   .literal(from)
                                   .literal(" to ")
                                   .literal(to)
                                   .literal(" (")
                                   .literal(ec.message())
                                   .literal(")"));
    }
    return true;
}

struct Distribution {
    std::string name;
    std::string version;
    std::vector<std::string> modules;
};

//   RECORD 的每一行是 CSV，第一个字段就是 wheel 装到根上的相对路径；带逗号的路径在引号里。
std::string first_csv_field(const std::string &line) {
    if (line.empty())
        return std::string();
    if (line.front() != '"') {
        const std::size_t comma = line.find(',');
        return comma == std::string::npos ? line : line.substr(0, comma);
    }
    std::string field;
    for (std::size_t at = 1; at < line.size(); ++at) {
        if (line[at] != '"') {
            field.push_back(line[at]);
            continue;
        }
        if (at + 1 < line.size() && line[at + 1] == '"') {
            field.push_back('"');
            ++at;
            continue;
        }
        break;
    }
    return field;
}

bool an_import_name(const std::string &name) {
    if (name.empty() || name.front() == '_')
        return false;
    for (const char one : name) {
        const unsigned char byte = static_cast<unsigned char>(one);
        if (std::isalnum(byte) == 0 && one != '_')
            return false;
    }
    return true;
}

//   哪个名字能 import 是 wheel 装出来的事实，不是发行版名字推得出来的（opencv-python 装的是 cv2）：根上带
//   __init__.py 的目录是包，根上的 .py / .pyd / .so 是模块。
void modules_from_record(const std::string &record, std::vector<std::string> *modules) {
    std::ifstream input(record.c_str(), std::ios::binary);
    std::string line;
    const std::string init = "__init__.py";
    while (std::getline(input, line)) {
        const std::string path = first_csv_field(line);
        if (path.empty())
            continue;
        const std::size_t slash = path.find('/');
        std::string candidate;
        if (slash == std::string::npos) {
            const std::size_t dot = path.find_last_of('.');
            if (dot == std::string::npos)
                continue;
            const std::string suffix = path.substr(dot);
            if (suffix != ".py" && suffix != ".pyd" && suffix != ".so")
                continue;
            candidate = path.substr(0, dot);
        } else if (slash + 1 + init.size() == path.size() && path.compare(slash + 1, init.size(), init) == 0) {
            candidate = path.substr(0, slash);
        }
        if (!an_import_name(candidate))
            continue;
        if (std::find(modules->begin(), modules->end(), candidate) == modules->end())
            modules->push_back(candidate);
    }
}

bool read_metadata(const std::string &dist_info, Distribution *one) {
    std::ifstream input(joined(dist_info, "METADATA").c_str(), std::ios::binary);
    if (!input)
        return false;
    std::string line;
    while (std::getline(input, line)) {
        if (!line.empty() && line.back() == '\r')
            line.pop_back();
        if (line.empty())
            break;
        if (line.compare(0, 6, "Name: ") == 0)
            one->name = line.substr(6);
        else if (line.compare(0, 9, "Version: ") == 0)
            one->version = line.substr(9);
    }
    return !one->name.empty();
}

std::vector<Distribution> distributions_in(const std::string &root) {
    std::vector<Distribution> found;
    if (root.empty() || !directory_exists(root))
        return found;
    const std::string suffix = ".dist-info";
    std::error_code ec;
    std::filesystem::directory_iterator entry(from_utf8(root), ec);
    const std::filesystem::directory_iterator end;
    for (; !ec && entry != end; entry.increment(ec)) {
        std::error_code kind;
        if (!entry->is_directory(kind) || kind)
            continue;
        const std::string path = to_utf8(entry->path());
        const std::string name = to_utf8(entry->path().filename());
        if (name.size() <= suffix.size() || name.compare(name.size() - suffix.size(), suffix.size(), suffix) != 0)
            continue;
        Distribution one;
        if (!read_metadata(path, &one))
            continue;
        modules_from_record(joined(path, "RECORD"), &one.modules);
        found.push_back(one);
    }
    std::sort(found.begin(), found.end(),
              [](const Distribution &left, const Distribution &right) { return left.name < right.name; });
    return found;
}

struct Pip {
    std::string program;
    std::vector<std::string> prefix;
    std::string version;
};

std::string command_text(const std::string &program, const std::vector<std::string> &args) {
    TextBuilder out;
    out.literal(program);
    for (const std::string &arg : args)
        out.literal(" ").literal(arg);
    return out.take();
}

std::string first_line_of(const std::string &text) {
    const std::size_t end = text.find('\n');
    const std::string line = end == std::string::npos ? text : text.substr(0, end);
    const std::size_t last = line.find_last_not_of(" \t\r");
    return last == std::string::npos ? std::string("(it said nothing)") : line.substr(0, last + 1);
}

bool parse_pip_version(const std::string &output, long long *major, std::string *version) {
    std::size_t at = output.find("pip ");
    if (at == std::string::npos)
        return false;
    at += 4;
    const std::size_t begin = at;
    while (at < output.size() && (std::isdigit(static_cast<unsigned char>(output[at])) != 0 || output[at] == '.'))
        ++at;
    if (at == begin)
        return false;
    *version = output.substr(begin, at - begin);
    *major = std::strtoll(version->c_str(), nullptr, 10);
    return true;
}

//   pip 只有一份，且是用户自己的：它当解析器与下载器，装进哪一格由这里说。
bool find_pip(Pip *pip, std::string *problem) {
    std::vector<Pip> candidates;
    const char *const handed = mmdm::environment(kPipPythonVariable);
    if (handed != nullptr && *handed != 0)
        candidates.push_back(Pip{handed, {}, std::string()});
    candidates.push_back(Pip{"python3", {}, std::string()});
    candidates.push_back(Pip{"python", {}, std::string()});
#ifdef _WIN32
    candidates.push_back(Pip{"py", {"-3"}, std::string()});
#endif
    std::vector<std::string> attempts;
    for (const Pip &candidate : candidates) {
        std::vector<std::string> args = candidate.prefix;
        args.push_back("-m");
        args.push_back("pip");
        args.push_back("--version");
        const std::string spelled = command_text(candidate.program, args);
        const ChildRun run = run_child(candidate.program, args);
        if (!run.started) {
            attempts.push_back(TextBuilder().literal(spelled).literal(" -> ").literal(run.problem).take());
            continue;
        }
        if (run.exit_code != 0) {
            attempts.push_back(TextBuilder()
                                   .literal(spelled)
                                   .literal(" -> exit ")
                                   .integer(run.exit_code)
                                   .literal(": ")
                                   .literal(first_line_of(run.output))
                                   .take());
            continue;
        }
        long long major = 0;
        std::string version;
        if (!parse_pip_version(run.output, &major, &version)) {
            attempts.push_back(TextBuilder()
                                   .literal(spelled)
                                   .literal(" -> it named no pip version: ")
                                   .literal(first_line_of(run.output))
                                   .take());
            continue;
        }
        if (major < kMinimumPipMajor) {
            attempts.push_back(TextBuilder()
                                   .literal(spelled)
                                   .literal(" -> pip ")
                                   .literal(version)
                                   .literal(" is older than ")
                                   .integer(kMinimumPipMajor)
                                   .take());
            continue;
        }
        pip->program = candidate.program;
        pip->prefix = candidate.prefix;
        pip->version = version;
        return true;
    }
    TextBuilder why;
    why.literal(
           "no pip to fetch with: this gesture runs a pip of your own and keeps the wheels it fetches, so it needs "
           "pip ")
        .integer(kMinimumPipMajor)
        .literal(" or newer reached as '<python> -m pip' ($")
        .literal(kPipPythonVariable)
        .literal(" names the interpreter to ask). What was tried:");
    for (const std::string &attempt : attempts)
        why.literal("\n  ").literal(attempt);
    *problem = why.take();
    return false;
}

const char *wheel_platform() {
#ifdef _WIN32
#if defined(_M_ARM64)
    return "win_arm64";
#else
    return "win_amd64";
#endif
#else
#if defined(__aarch64__)
    return "manylinux_2_17_aarch64";
#elif defined(__x86_64__)
    return "manylinux_2_17_x86_64";
#else
    return nullptr;
#endif
#endif
}

std::string abi_tag_of(const std::string &version) {
    TextBuilder out;
    out.literal("cp");
    for (const char one : version) {
        if (std::isdigit(static_cast<unsigned char>(one)) != 0)
            out.push(one);
    }
    return out.take();
}

//   这几条旗标是「装给这个解释器」的全部内容：少了它们，pip 会按它自己那一台机器的解释器挑轮子。
bool wheel_flags(const PythonRuntime &runtime, std::vector<std::string> *flags, std::string *problem) {
    const char *const platform = wheel_platform();
    if (platform == nullptr)
        return refuse(problem, TextBuilder().literal("this build has no wheel platform tag, so no wheel can be chosen "
                                                     "for it"));
    if (runtime.version.empty())
        return refuse(problem, TextBuilder().literal("the CPython series this exe runs could not be read, so no wheel "
                                                     "can be chosen for it"));
    const std::string abi = abi_tag_of(runtime.version);
    flags->insert(flags->end(), {"--disable-pip-version-check", "--no-input", "--only-binary=:all:", "--platform",
                                 platform, "--implementation", "cp", "--python-version", runtime.version, "--abi", abi,
                                 "--abi", "abi3", "--abi", "none"});
    return true;
}

//   探针自己把刚取回来的那一格放到搜索路径最前面：这里判的是这棵树，不是这台机器上碰巧也在路径上的另一份。
std::string probe_script(const std::string &staged_root, const std::vector<std::string> &modules) {
    TextBuilder script;
    script.literal("import sys\n");
    script.literal("sys.path.insert(0, ").text(staged_root).literal(")\n\n");
    script.literal("for name in (");
    for (const std::string &module : modules)
        script.text(module).literal(", ");
    script.literal("):\n");
    script.literal("    print(\"").literal(kProbeTag).literal("try\\t\" + name, flush=True)\n");
    script.literal("    try:\n");
    script.literal("        module = __import__(name)\n");
    script.literal("    except BaseException as failure:\n");
    script.literal("        print(\"").literal(kProbeTag);
    script.literal("failed\\t\" + name + \"\\t\" + type(failure).__name__ + \": \" + str(failure), flush=True)\n");
    script.literal("    else:\n");
    script.literal("        print(\"").literal(kProbeTag);
    script.literal("imported\\t\" + name + \"\\t\" + str(getattr(module, \"__version__\", \"\")) + \"\\t\" +"
                   " str(getattr(module, \"__file__\", \"\")), flush=True)\n");
    return script.take();
}

std::vector<std::string> split_tabs(const std::string &line) {
    std::vector<std::string> fields;
    std::size_t begin = 0;
    for (;;) {
        const std::size_t tab = line.find('\t', begin);
        if (tab == std::string::npos) {
            fields.push_back(line.substr(begin));
            return fields;
        }
        fields.push_back(line.substr(begin, tab - begin));
        begin = tab + 1;
    }
}

std::string a_path_as_compared(std::string path) {
    for (char &one : path) {
        if (one == '\\')
            one = '/';
#ifdef _WIN32
        one = static_cast<char>(std::tolower(static_cast<unsigned char>(one)));
#endif
    }
    return path;
}

bool under(const std::string &file, const std::string &root) {
    const std::string folded = a_path_as_compared(file);
    const std::string within = a_path_as_compared(root);
    return !folded.empty() && folded.compare(0, within.size(), within) == 0;
}

//   换上去之前用这个 exe 自己的解释器真的 import 一次：ABI、它自带的 DLL、剪过的 sys.path 都在这一趟里判掉。
//   判的是子进程，所以一个坏 .pyd 崩的是它，不是这次安装。
bool verify(const std::string &staging, const std::vector<std::string> &modules, std::string *problem) {
    if (modules.empty())
        return true;
    const std::string staged_root = joined(staging, "packages");
    const std::string probe = joined(staging, kProbeName);
    if (!write_text(probe, probe_script(staged_root, modules), problem))
        return false;
    const std::string exe = executable_path();
    if (exe.empty())
        return refuse(problem, TextBuilder().literal("this program's own path cannot be read, so the new tree cannot "
                                                     "be probed"));
    const ChildRun run = run_child(exe, {"python", probe}, {ChildEnvironment{"MMDM_DATA_DIR", staging}});
    if (!run.started)
        return refuse(problem, TextBuilder().literal("the probe run did not start: ").literal(run.problem));
    const std::size_t tag_size = std::strlen(kProbeTag);
    std::string current;
    std::vector<std::string> imported;
    std::size_t begin = 0;
    while (begin < run.output.size()) {
        std::size_t end = run.output.find('\n', begin);
        if (end == std::string::npos)
            end = run.output.size();
        const std::string line = run.output.substr(begin, end - begin);
        begin = end + 1;
        if (line.compare(0, tag_size, kProbeTag) != 0)
            continue;
        const std::vector<std::string> fields = split_tabs(line.substr(tag_size));
        if (fields.empty())
            continue;
        if (fields[0] == "try" && fields.size() > 1) {
            current = fields[1];
        } else if (fields[0] == "failed" && fields.size() > 2) {
            return refuse(problem, TextBuilder()
                                       .literal("the fetched tree does not import, so nothing was changed: ")
                                       .literal(fields[1])
                                       .literal(" -> ")
                                       .literal(fields[2]));
        } else if (fields[0] == "imported" && fields.size() > 1) {
            if (fields.size() > 3 && !fields[3].empty() && !under(fields[3], staged_root)) {
                return refuse(problem, TextBuilder()
                                           .literal("the fetched tree does not answer for ")
                                           .literal(fields[1])
                                           .literal(": importing it took ")
                                           .literal(fields[3])
                                           .literal(", which is not under ")
                                           .literal(staged_root)
                                           .literal(", so nothing was changed"));
            }
            imported.push_back(fields[1]);
        }
    }
    if (imported.size() == modules.size() && run.exit_code == 0)
        return true;
    TextBuilder why;
    why.literal("importing ");
    if (!current.empty())
        why.literal(current).literal(" ");
    why.literal("in the fetched tree did not finish (exit ")
        .integer(run.exit_code)
        .literal("), so nothing was changed");
    if (!run.output.empty())
        why.literal(":\n").literal(run.output);
    return refuse(problem, why);
}

//   装与卸是同一件事：把 requirements.txt 重算一遍，装进一个空目录，判一遍，再整棵换上去。原地升级会让旧
//   版本的文件与 dist-info 留下来（pip 的 --target 只覆盖不删），那样 import 得到的和元数据说的不是一回事。
bool rebuild(const DataDirs &dirs, const std::vector<std::string> &requirements,
             const std::vector<std::string> &passthrough, std::string *problem, std::string *summary) {
    const std::string root = packages_dir(dirs);
    if (root.empty())
        return refuse(problem, TextBuilder().literal("this program reports no data root, so there is nowhere to "
                                                     "install into"));
    std::string ensure_error;
    if (!ensure_data_dirs(dirs, &ensure_error))
        return refuse(problem, TextBuilder().literal("the data root could not be made ready: ").literal(ensure_error));

    const PythonRuntime runtime = resolve_python_runtime();
    if (!runtime.error.empty())
        return refuse(problem, TextBuilder()
                                   .literal("the CPython runtime this exe would use is not usable, so nothing could be "
                                            "installed into it or checked afterwards: ")
                                   .literal(runtime.error));

    const std::string staging = joined(dirs.root, kStagingName);
    const std::string staged_root = joined(staging, "packages");
    if (!remove_tree(staging))
        return refuse(problem,
                      TextBuilder().literal("the staging root ").literal(staging).literal(" cannot be removed"));
    std::error_code ec;
    std::filesystem::create_directories(from_utf8(staged_root), ec);
    if (ec)
        return refuse(problem, TextBuilder()
                                   .literal("the staging root ")
                                   .literal(staged_root)
                                   .literal(" cannot be made (")
                                   .literal(ec.message())
                                   .literal(")"));

    std::string pip_version = "(not needed: nothing is required)";
    if (!requirements.empty()) {
        std::vector<std::string> flags;
        if (!wheel_flags(runtime, &flags, problem)) {
            remove_tree(staging);
            return false;
        }
        Pip pip;
        if (!find_pip(&pip, problem)) {
            remove_tree(staging);
            return false;
        }
        pip_version = pip.version;
        std::vector<std::string> args = pip.prefix;
        args.insert(args.end(), {"-m", "pip", "install"});
        args.insert(args.end(), flags.begin(), flags.end());
        args.push_back("--target");
        args.push_back(staged_root);
        args.insert(args.end(), requirements.begin(), requirements.end());
        args.insert(args.end(), passthrough.begin(), passthrough.end());
        const ChildRun run = run_child(
            pip.program, args,
            {ChildEnvironment{"PYTHONIOENCODING", "utf-8"}, ChildEnvironment{"PIP_DISABLE_PIP_VERSION_CHECK", "1"}},
            true);
        if (!run.started || run.exit_code != 0) {
            TextBuilder why;
            if (!run.started)
                why.literal("pip did not start: ").literal(run.problem);
            else
                why.literal("pip failed (exit ").integer(run.exit_code).literal(")");
            why.literal(", so nothing was changed. It said:\n")
                .literal(run.output.empty() ? std::string("(nothing)") : run.output);
            remove_tree(staging);
            return refuse(problem, why);
        }
    }

    if (!write_text(joined(staged_root, kRequirementsName), requirements_text(requirements), problem)) {
        remove_tree(staging);
        return false;
    }
    const std::vector<Distribution> installed = distributions_in(staged_root);
    if (!requirements.empty() && installed.empty()) {
        remove_tree(staging);
        return refuse(problem, TextBuilder().literal("pip reported success but the fetched tree holds no "
                                                     "distribution, so nothing was changed"));
    }
    std::vector<std::string> modules;
    for (const Distribution &one : installed) {
        for (const std::string &module : one.modules) {
            if (std::find(modules.begin(), modules.end(), module) == modules.end())
                modules.push_back(module);
        }
    }
    std::sort(modules.begin(), modules.end());
    if (!verify(staging, modules, problem)) {
        remove_tree(staging);
        return false;
    }

    const std::string replaced = joined(dirs.root, kReplacedName);
    remove_tree(replaced);
    if (directory_exists(root) && !move_path(root, replaced, problem)) {
        remove_tree(staging);
        return false;
    }
    if (!move_path(staged_root, root, problem)) {
        std::string ignored;
        if (directory_exists(replaced))
            move_path(replaced, root, &ignored);
        remove_tree(staging);
        return false;
    }
    if (!remove_tree(staging))
        warn(TextBuilder().literal("the staging root ").literal(staging).literal(" could not be removed").take());
    if (directory_exists(replaced) && !remove_tree(replaced))
        warn(TextBuilder()
                 .literal("the tree this one replaced (")
                 .literal(replaced)
                 .literal(") could not be removed")
                 .take());

    TextBuilder line;
    line.literal("pip ")
        .literal(pip_version)
        .literal(" fetched ")
        .integer(static_cast<long long>(installed.size()))
        .literal(" distribution(s); ")
        .integer(static_cast<long long>(modules.size()))
        .literal(" module(s) imported in a probe run");
    *summary = line.take();
    return true;
}

int list_packages() {
    const DataDirs dirs = resolve_data_dirs();
    const std::string root = packages_dir(dirs);
    if (root.empty()) {
        return fail(TextBuilder()
                        .literal("packages list: this program reports no data root (")
                        .literal(dirs.error)
                        .literal(")")
                        .take());
    }
    say(TextBuilder().literal("[INFO] packages root: ").literal(root).take());
    const std::vector<std::string> requirements = read_requirements(joined(root, kRequirementsName));
    TextBuilder wanted;
    wanted.literal("[INFO] requirements: ");
    if (requirements.empty()) {
        wanted.literal("(none)");
    } else {
        for (std::size_t at = 0; at < requirements.size(); ++at) {
            if (at != 0)
                wanted.literal(", ");
            wanted.literal(requirements[at]);
        }
    }
    say(wanted.take());
    const std::vector<Distribution> installed = distributions_in(root);
    if (installed.empty()) {
        say("[INFO] nothing is installed");
        return operators::kJudgedYes;
    }
    for (const Distribution &one : installed) {
        TextBuilder line;
        line.literal("[INFO]   ").literal(one.name).literal(" ").literal(one.version).literal("  modules=");
        if (one.modules.empty())
            line.literal("(no import name could be read)");
        for (std::size_t at = 0; at < one.modules.size(); ++at) {
            if (at != 0)
                line.literal(",");
            line.literal(one.modules[at]);
        }
        say(line.take());
    }
    return operators::kJudgedYes;
}

int install_or_remove(bool installing, const std::vector<std::string> &words,
                      const std::vector<std::string> &passthrough) {
    const DataDirs dirs = resolve_data_dirs();
    const std::string root = packages_dir(dirs);
    if (root.empty()) {
        return fail(TextBuilder()
                        .literal("packages: this program reports no data root, so there is no root to install "
                                 "into (")
                        .literal(dirs.error)
                        .literal(")")
                        .take());
    }
    std::vector<std::string> requirements = read_requirements(joined(root, kRequirementsName));
    if (installing) {
        for (const std::string &requirement : words) {
            const std::string name = compared_name(name_of_requirement(requirement));
            if (name.empty()) {
                return fail(TextBuilder()
                                .literal("packages install: '")
                                .literal(requirement)
                                .literal("' does not begin with a distribution name")
                                .take());
            }
            bool replaced = false;
            for (std::string &line : requirements) {
                if (compared_name(name_of_requirement(line)) == name) {
                    line = requirement;
                    replaced = true;
                    break;
                }
            }
            if (!replaced)
                requirements.push_back(requirement);
        }
    } else {
        for (const std::string &word : words) {
            const std::string name = compared_name(word);
            std::vector<std::string> kept;
            bool found = false;
            for (const std::string &line : requirements) {
                if (compared_name(name_of_requirement(line)) == name) {
                    found = true;
                    continue;
                }
                kept.push_back(line);
            }
            if (!found) {
                TextBuilder why;
                why.literal("packages remove: ").literal(kRequirementsName).literal(" does not name '").literal(word);
                why.literal("' (it names ");
                if (requirements.empty())
                    why.literal("nothing");
                for (std::size_t at = 0; at < requirements.size(); ++at) {
                    if (at != 0)
                        why.literal(", ");
                    why.literal(name_of_requirement(requirements[at]));
                }
                why.literal(")");
                return fail(why.take());
            }
            requirements = kept;
        }
    }

    std::string problem;
    std::string summary;
    if (!rebuild(dirs, requirements, passthrough, &problem, &summary))
        return fail(problem);
    say(TextBuilder()
            .literal("[OK] packages ")
            .literal(installing ? "install" : "remove")
            .literal(": ")
            .literal(summary)
            .literal("; root=")
            .literal(root)
            .take());
    if (!installing) {
        const std::vector<Distribution> installed = distributions_in(root);
        for (const std::string &word : words) {
            const std::string name = compared_name(word);
            for (const Distribution &one : installed) {
                if (compared_name(one.name) == name) {
                    warn(TextBuilder()
                             .literal(one.name)
                             .literal(" is still in the root: what else is named in ")
                             .literal(kRequirementsName)
                             .literal(" needs it")
                             .take());
                }
            }
        }
    }
    return operators::kJudgedYes;
}

int usage_refusal() {
    return fail(TextBuilder()
                    .literal("packages needs one of these values:\n")
                    .literal("  install <requirement>... [-- <pip arguments...>]  add to ")
                    .literal(kRequirementsName)
                    .literal(" and refetch the whole root\n")
                    .literal("  remove <name>... [-- <pip arguments...>]          drop from ")
                    .literal(kRequirementsName)
                    .literal(" and refetch the whole root\n")
                    .literal("  list                                            what the root holds\n")
                    .literal("the wheels are fetched by a pip of your own ('<python> -m pip'; $")
                    .literal(kPipPythonVariable)
                    .literal(" names the interpreter to ask)")
                    .take());
}

}

int run_packages_gesture(const std::vector<std::string> &args) {
    if (args.empty())
        return usage_refusal();
    const std::string what = args.front();
    std::vector<std::string> words;
    std::vector<std::string> passthrough;
    bool past_the_dash = false;
    for (std::size_t at = 1; at < args.size(); ++at) {
        if (!past_the_dash && args[at] == "--") {
            past_the_dash = true;
            continue;
        }
        if (past_the_dash)
            passthrough.push_back(args[at]);
        else
            words.push_back(args[at]);
    }
    if (what == "list") {
        if (!words.empty() || !passthrough.empty())
            return fail("packages list takes nothing else: it reads the root and prints what is in it");
        return list_packages();
    }
    if (what == "install" || what == "remove") {
        if (words.empty()) {
            return fail(TextBuilder()
                            .literal("packages ")
                            .literal(what)
                            .literal(" needs at least one ")
                            .literal(what == "install" ? "requirement" : "name")
                            .take());
        }
        for (const std::string &word : words) {
            if (!word.empty() && word.front() == '-') {
                return fail(TextBuilder()
                                .literal("packages ")
                                .literal(what)
                                .literal(": '")
                                .literal(word)
                                .literal("' is an argument of pip's, so it goes after '--'")
                                .take());
            }
        }
        return install_or_remove(what == "install", words, passthrough);
    }
    return fail(TextBuilder()
                    .literal("packages got '")
                    .literal(what)
                    .literal("', which is not one of install / remove / list")
                    .take());
}

}
}
