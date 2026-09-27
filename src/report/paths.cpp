#include "report/paths.h"

#include <algorithm>
#include <cctype>

namespace mmdm {
namespace {

bool is_drive_root(const std::string& path) {
    return path.size() >= 2 && std::isalpha(static_cast<unsigned char>(path[0])) != 0 && path[1] == ':';
}

char lower_ascii(char c) { return static_cast<char>(std::tolower(static_cast<unsigned char>(c))); }

// 盘符/UNC 的 root 比较：只在这里做一次大小写不敏感（Windows 的 'D:' 与 'd:' 是同一个卷）。
bool same_root(const std::string& a, const std::string& b) {
    if (a.size() != b.size()) return false;
    for (std::size_t i = 0; i < a.size(); ++i) {
        if (lower_ascii(a[i]) != lower_ascii(b[i])) return false;
    }
    return true;
}

std::string lower_ascii_copy(const std::string& text) {
    std::string out = text;
    for (char& c : out) c = lower_ascii(c);
    return out;
}

}  // namespace

SplitPath split_path(const std::string& path) {
    std::string text;
    text.reserve(path.size());
    for (char c : path) text.push_back(c == '\\' ? '/' : c);

    SplitPath out;
    std::size_t start = 0;
    if (text.size() >= 2 && text[0] == '/' && text[1] == '/') {
        // UNC：//server/share 整体进 root（大小写不敏感地比较，但原样保留）。
        std::size_t third = text.find('/', 2);
        std::size_t fourth = third == std::string::npos ? std::string::npos : text.find('/', third + 1);
        if (fourth == std::string::npos) {
            out.root = text;
            return out;
        }
        out.root = text.substr(0, fourth);
        start = fourth + 1;
    } else if (is_drive_root(text)) {
        out.root = text.substr(0, 2);
        if (text.size() > 2 && text[2] == '/') {
            out.root += "/";
            start = 3;
        } else {
            start = 2;
        }
    } else if (!text.empty() && text[0] == '/') {
        out.root = "/";
        start = 1;
    }

    while (start <= text.size()) {
        std::size_t slash = text.find('/', start);
        const std::string part = text.substr(start, slash == std::string::npos ? std::string::npos : slash - start);
        if (part == "..") {
            if (!out.parts.empty() && out.parts.back() != "..") {
                out.parts.pop_back();
            } else if (out.root.empty()) {
                out.parts.push_back("..");
            }
            // root 存在时 '..' 到顶就丢弃（'/..' == '/'）。
        } else if (!part.empty() && part != ".") {
            out.parts.push_back(part);
        }
        if (slash == std::string::npos) break;
        start = slash + 1;
    }
    return out;
}

std::string join_path(const SplitPath& split) {
    std::string out = split.root;
    for (std::size_t i = 0; i < split.parts.size(); ++i) {
        if (!out.empty() && out.back() != '/') out += "/";
        out += split.parts[i];
    }
    if (out.empty()) out = ".";
    return out;
}

std::string path_normalize(const std::string& path) { return join_path(split_path(path)); }

bool path_is_absolute(const std::string& path) { return !split_path(path).root.empty(); }

std::string path_absolute(const std::string& base_dir, const std::string& path) {
    if (path_is_absolute(path)) return path_normalize(path);
    return path_normalize(path_join_text(base_dir, path));
}

std::string path_relative(const std::string& from_dir, const std::string& to_path) {
    const SplitPath from = split_path(from_dir);
    const SplitPath to = split_path(path_is_absolute(to_path) ? to_path : path_join_text(from_dir, to_path));
    if (!same_root(from.root, to.root)) return join_path(to);   // 跨盘：没有相对形式
    std::size_t common = 0;
    while (common < from.parts.size() && common < to.parts.size() && from.parts[common] == to.parts[common]) {
        ++common;
    }
    std::string out;
    for (std::size_t i = common; i < from.parts.size(); ++i) out += "../";
    for (std::size_t i = common; i < to.parts.size(); ++i) {
        out += to.parts[i];
        if (i + 1 != to.parts.size()) out += "/";
    }
    if (out.empty()) return ".";
    return out;
}

std::string path_parent(const std::string& path) {
    SplitPath split = split_path(path);
    if (split.parts.empty()) return split.root.empty() ? std::string(".") : split.root;
    split.parts.pop_back();
    if (split.parts.empty()) return split.root.empty() ? std::string(".") : split.root;
    return join_path(split);
}

std::string path_file_name(const std::string& path) {
    const SplitPath split = split_path(path);
    return split.parts.empty() ? std::string() : split.parts.back();
}

std::string path_join_text(const std::string& a, const std::string& b) {
    if (a.empty()) return b;
    if (path_is_absolute(b)) return b;
    std::string out = a;
    if (out.back() != '/' && out.back() != ':') out += "/";
    out += b;
    return out;
}

}  // namespace mmdm
