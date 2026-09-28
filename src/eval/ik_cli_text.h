// 本票（票 08）三个算子共用的**命令行文本**小工具：解析参数里的数字/三元组/列表，格式化数字。
//
// 为什么单独一份：internal_ik（票 07）/ fk_to_ik / ik_takeover / collapse 四个算子都要解析
// "x,y,z"、"0-30"、"--limits 的骨名" 这类文本。散在四个 .cpp 里各写一份必然漂
// （票 01 的教训：同一件事曾有 8 份实现，改一处就漏一处）。这里只放**纯文本**工具：
//   * 不碰 VMD/PMX 的任何字节（写盘唯一实现仍然是 src/io/vmd_file.cpp）；
//   * 不碰骨架/约束的数据结构（那些在 ik_constraint_graph.h 与 internal_ik.h）。
//
// 数字格式化一律 %.9g：float32 的十进制往返（9 位有效数字足够）与票 07 的日志同一套写法
// （std::to_string 只有 6 位小数，会掩盖 0.23 这种量级的真值）。
#pragma once

#include "core/scene.h"

#include <algorithm>
#include <cstdio>
#include <cstdlib>
#include <string>
#include <vector>

namespace mmdm {

inline constexpr double kIkDegreesToRadians = 3.14159265358979323846 / 180.0;

inline std::string ik_trim(const std::string& text) {
    std::size_t begin = 0, end = text.size();
    while (begin < end && (text[begin] == ' ' || text[begin] == '\t' || text[begin] == '\r')) ++begin;
    while (end > begin && (text[end - 1] == ' ' || text[end - 1] == '\t' || text[end - 1] == '\r')) --end;
    return text.substr(begin, end - begin);
}

inline std::vector<std::string> ik_split(const std::string& text, char separator) {
    std::vector<std::string> out;
    std::string current;
    for (char c : text) {
        if (c == separator) {
            out.push_back(current);
            current.clear();
        } else {
            current.push_back(c);
        }
    }
    out.push_back(current);
    return out;
}

inline bool ik_parse_int(const std::string& text, long long& out) {
    const std::string trimmed = ik_trim(text);
    if (trimmed.empty()) return false;
    char* end = nullptr;
    const long long value = std::strtoll(trimmed.c_str(), &end, 10);
    if (end == nullptr || *end != '\0') return false;
    out = value;
    return true;
}

inline bool ik_parse_float(const std::string& text, double& out) {
    const std::string trimmed = ik_trim(text);
    if (trimmed.empty()) return false;
    char* end = nullptr;
    const double value = std::strtod(trimmed.c_str(), &end);
    if (end == nullptr || *end != '\0') return false;
    out = value;
    return true;
}

// "x,y,z" → Vec3（不做度/弧度换算：调用方决定）。
inline bool ik_parse_triple(const std::string& text, Vec3& out, std::string& error) {
    const std::vector<std::string> parts = ik_split(text, ',');
    if (parts.size() != 3) {
        error = "expected three comma separated numbers, got '" + text + "'";
        return false;
    }
    double values[3] = {0.0, 0.0, 0.0};
    for (int i = 0; i < 3; i++) {
        if (!ik_parse_float(parts[static_cast<std::size_t>(i)], values[i])) {
            error = "expected a number, got '" + ik_trim(parts[static_cast<std::size_t>(i)]) + "' (in '" + text + "')";
            return false;
        }
    }
    out = Vec3{static_cast<float>(values[0]), static_cast<float>(values[1]), static_cast<float>(values[2])};
    return true;
}

inline Vec3 ik_degrees_to_radians(const Vec3& degrees) {
    return Vec3{static_cast<float>(degrees.x * kIkDegreesToRadians),
                static_cast<float>(degrees.y * kIkDegreesToRadians),
                static_cast<float>(degrees.z * kIkDegreesToRadians)};
}

inline Vec3 ik_radians_to_degrees(const Vec3& radians) {
    return Vec3{static_cast<float>(radians.x / kIkDegreesToRadians),
                static_cast<float>(radians.y / kIkDegreesToRadians),
                static_cast<float>(radians.z / kIkDegreesToRadians)};
}

inline std::string ik_text_vec(const Vec3& v, const char* format = "%.9g,%.9g,%.9g") {
    char buffer[192];
    std::snprintf(buffer, sizeof(buffer), format, static_cast<double>(v.x), static_cast<double>(v.y),
                  static_cast<double>(v.z));
    return buffer;
}

inline std::string ik_text_number(double value, const char* format = "%.9g") {
    char buffer[64];
    std::snprintf(buffer, sizeof(buffer), format, value);
    return buffer;
}

// "12" / "0-30" / "0,3,5-7" → 帧号列表（升序、去重）。
// 两头的空格与空项都容忍（"" 会给出一个空列表而不是报错），但**倒序区间**（5-3）与**非数字**一律报错：
// 静默丢掉一段接管标记会让「只动一帧」的验收变成假绿。
inline bool ik_parse_frame_spec(const std::string& text, std::vector<FrameIndex>& out, std::string& error) {
    out.clear();
    for (const std::string& raw_entry : ik_split(text, ',')) {
        const std::string entry = ik_trim(raw_entry);
        if (entry.empty()) continue;
        const std::size_t dash = entry.find('-');
        if (dash == std::string::npos) {
            long long frame = 0;
            if (!ik_parse_int(entry, frame)) {
                error = "expected a frame number, got '" + entry + "'";
                return false;
            }
            if (frame < 0) {
                error = "frame numbers must not be negative, got " + std::to_string(frame);
                return false;
            }
            out.push_back(static_cast<FrameIndex>(frame));
            continue;
        }
        long long first = 0, last = 0;
        if (!ik_parse_int(entry.substr(0, dash), first) || !ik_parse_int(entry.substr(dash + 1), last)) {
            error = "expected a range 'first-last', got '" + entry + "'";
            return false;
        }
        if (first < 0 || last < 0 || last < first) {
            error = "a range must satisfy 0 <= first <= last, got '" + entry + "'";
            return false;
        }
        for (long long frame = first; frame <= last; frame++) out.push_back(static_cast<FrameIndex>(frame));
    }
    std::sort(out.begin(), out.end());
    out.erase(std::unique(out.begin(), out.end()), out.end());
    return true;
}

}  // namespace mmdm
