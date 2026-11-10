#include "fixtures/dsl/spec_write.h"

#include "core/app_paths.h"
#include "core/log_line.h"
#include "fixtures/dsl/spec_language.h"
#include "fixtures/fixture_specs.h"
#include "fixtures/probe.h"
#include "io/pmx_file.h"
#include "io/text_encoding.h"
#include "io/vmd_file.h"

#include <algorithm>
#include <cstdint>
#include <filesystem>
#include <fstream>
#include <string>
#include <vector>

namespace mmdm {
namespace fixtures {
namespace dsl {
namespace {

std::string join(const std::string &dir, const std::string &name) {
    if (dir.empty())
        return name;
    const char last = dir[dir.size() - 1];
    const bool slash = last == char(47) || last == char(92);
    return slash ? dir + name : dir + "/" + name;
}

bool write_bytes(const std::string &path, const std::vector<std::uint8_t> &bytes, std::string *err) {
    std::ofstream file(std::filesystem::path(io::utf8_to_wide(path)), std::ios::binary | std::ios::trunc);
    if (!file) {
        if (err != nullptr)
            *err = "cannot open for writing: " + path;
        return false;
    }
    if (!bytes.empty())
        file.write(reinterpret_cast<const char *>(bytes.data()), std::streamsize(bytes.size()));
    file.close();
    if (!file) {
        if (err != nullptr)
            *err = "write failed: " + path;
        return false;
    }
    return true;
}

std::vector<std::string> spec_file_names(const std::string &dir) {
    std::vector<std::string> out;
    std::error_code ec;
    const std::filesystem::path root(io::utf8_to_wide(dir));
    for (std::filesystem::directory_iterator it(root, ec), end; !ec && it != end; it.increment(ec)) {
        if (!it->is_regular_file(ec))
            continue;
        const std::string name = it->path().filename().u8string();
        if (name.size() > 5 && name.compare(name.size() - 5, 5, ".spec") == 0)
            out.push_back(name);
    }
    std::sort(out.begin(), out.end());
    return out;
}

enum class Decision { kWrite, kIdentical, kRefuse };

Decision decide(const std::string &path, const std::vector<std::uint8_t> &bytes, std::string *why) {
    if (!file_exists(path))
        return Decision::kWrite;
    std::vector<std::uint8_t> on_disk;
    std::string read_error;
    if (!read_file_bytes(path, on_disk, &read_error)) {
        *why = read_error;
        return Decision::kRefuse;
    }
    if (on_disk == bytes)
        return Decision::kIdentical;
    *why = "refusing to overwrite: the file on disk is not what this spec writes (on disk " +
           std::to_string(on_disk.size()) + " bytes, sha256 " + sha256_hex(on_disk) + "; this spec " +
           std::to_string(bytes.size()) + " bytes, sha256 " + sha256_hex(bytes) +
           "). A file on disk is a fact this operator does not overwrite";
    return Decision::kRefuse;
}

std::string plural(std::size_t count, const char *one, const char *many) {
    return std::to_string(count) + " " + (count == 1 ? one : many);
}

struct Report {
    OperatorResult *result = nullptr;
    bool ok = true;

    void fail(const std::string &text) {
        result->log.push_back(log_line(LogLevel::Fail, text));
        ok = false;
    }
    void note(const std::string &text) { result->log.push_back(log_line(LogLevel::Info, text)); }
    void good(const std::string &text) { result->log.push_back(log_line(LogLevel::Ok, text)); }
};

// 写后复核：同一份规格 POD 既写又比，所以这一比判的是写侧与读侧都不丢字段，判不出「写侧把规格读错了」
// ——那一半由不链接产品代码的字节读者判（tests/test_232_a_spec_writes_the_first_sample.py）。
bool write_pmx_fixture(const std::string &path, const std::string &label, const io::PmxFile &model, Report &report) {
    std::vector<std::uint8_t> bytes;
    std::string err;
    if (!io::write_pmx_bytes(model, bytes, &err)) {
        report.fail(label + ": " + err);
        return false;
    }
    std::string why;
    const Decision decision = decide(path, bytes, &why);
    if (decision == Decision::kRefuse) {
        report.fail(label + ": " + why);
        return false;
    }
    if (decision == Decision::kIdentical)
        report.note(label + ": already on disk with the bytes this spec writes (nothing was written)");
    else if (!write_bytes(path, bytes, &err)) {
        report.fail(label + ": " + err);
        return false;
    }
    std::vector<std::uint8_t> written;
    if (!read_file_bytes(path, written, &err)) {
        report.fail(label + ": " + err);
        return false;
    }
    io::PmxFile parsed;
    if (!parse_pmx(written, parsed, &err)) {
        report.fail(label + ": the byte reader rejected the bytes this spec wrote: " + err);
        return false;
    }
    std::vector<std::string> problems;
    compare_pmx(parsed, model, problems);
    validate_pmx(parsed, problems);
    if (!problems.empty()) {
        for (std::size_t i = 0; i < problems.size() && i < 8; ++i)
            report.fail(label + ": " + problems[i]);
        report.fail(label + ": " + std::to_string(problems.size()) +
                    " problem(s) between the bytes read back and "
                    "the spec");
        return false;
    }
    const Counts counts = counts_of(model);
    report.good(label + ": " + plural(counts.vertices, "vertex", "vertices") + ", " +
                plural(counts.indices, "index", "indices") + ", " + plural(counts.materials, "material", "materials") +
                ", " + plural(counts.bones, "bone", "bones") + ", " + plural(counts.morphs, "morph", "morphs") +
                " (read back, field by field)");
    return true;
}

bool write_vmd_fixture(const std::string &path, const std::string &label, const io::VmdFile &motion, Report &report) {
    std::vector<std::uint8_t> bytes;
    std::vector<std::string> warnings;
    std::string err;
    if (!io::write_vmd_bytes(motion, bytes, &err, &warnings)) {
        report.fail(label + ": " + err);
        return false;
    }
    for (const std::string &warning : warnings)
        report.result->log.push_back(log_line(LogLevel::Warn, label + ": " + warning));
    std::string why;
    const Decision decision = decide(path, bytes, &why);
    if (decision == Decision::kRefuse) {
        report.fail(label + ": " + why);
        return false;
    }
    if (decision == Decision::kIdentical)
        report.note(label + ": already on disk with the bytes this spec writes (nothing was written)");
    else if (!write_bytes(path, bytes, &err)) {
        report.fail(label + ": " + err);
        return false;
    }
    std::vector<std::uint8_t> written;
    if (!read_file_bytes(path, written, &err)) {
        report.fail(label + ": " + err);
        return false;
    }
    io::VmdFile parsed;
    if (!parse_vmd(written, parsed, &err)) {
        report.fail(label + ": the byte reader rejected the bytes this spec wrote: " + err);
        return false;
    }
    std::vector<std::string> problems;
    compare_vmd(parsed, expected_vmd(motion), problems);
    validate_vmd(parsed, problems);
    if (!problems.empty()) {
        for (std::size_t i = 0; i < problems.size() && i < 8; ++i)
            report.fail(label + ": " + problems[i]);
        report.fail(label + ": " + std::to_string(problems.size()) +
                    " problem(s) between the bytes read back and "
                    "the spec");
        return false;
    }
    report.good(label + ": " + plural(motion.bone_keys.size(), "bone key", "bone keys") + ", " +
                plural(motion.morph_keys.size(), "morph key", "morph keys") + ", " +
                plural(motion.camera_keys.size(), "camera key", "camera keys") + " (read back, field by field)");
    return true;
}

}

std::string default_spec_dir() { return join(executable_dir(), "fixtures/specs"); }

std::string default_spec_dir_note() {
    return "the default spec dir is " + default_spec_dir() +
           ", the one this operator reads when --spec-dir is absent (it sits next to the executable)";
}

bool generate_from_spec_dir(const std::string &spec_dir, const std::string &output_dir, OperatorResult &result) {
    Report report;
    report.result = &result;
    if (spec_dir.empty()) {
        report.fail("the spec dir is empty (it is the directory the .spec files live in)");
        result.ok = false;
        return false;
    }
    if (!directory_exists(spec_dir)) {
        report.fail("no such spec dir: " + spec_dir + " (" + default_spec_dir_note() + ")");
        result.ok = false;
        return false;
    }
    std::error_code ec;
    std::filesystem::create_directories(std::filesystem::path(io::utf8_to_wide(output_dir)), ec);
    if (ec || !directory_exists(output_dir)) {
        report.fail("cannot create output dir: " + output_dir);
        result.ok = false;
        return false;
    }
    report.note("spec dir: " + spec_dir);
    report.note("output dir: " + output_dir);
    const std::vector<std::string> names = spec_file_names(spec_dir);
    if (names.empty()) {
        report.fail("no .spec file in " + spec_dir + " (the directory holds the spec texts, one per fixture)");
        result.ok = false;
        return false;
    }
    for (const std::string &name : names) {
        const std::string path = join(spec_dir, name);
        SpecFile spec;
        SpecDiagnostic diagnostic;
        if (!parse_spec_file(path, spec, &diagnostic)) {
            report.fail(diagnostic_line(diagnostic));
            continue;
        }
        bool written = write_pmx_fixture(join(output_dir, spec.id + ".pmx"), spec.id + ".pmx", spec.pmx, report);
        written = write_vmd_fixture(join(output_dir, spec.id + ".vmd"), spec.id + ".vmd", spec.vmd, report) && written;
        if (written)
            report.note(name + ": wrote " + spec.id + ".pmx and " + spec.id + ".vmd");
    }
    result.ok = report.ok;
    result.log.push_back(report.ok ? log_line(LogLevel::Ok, "generate_fixtures: " + std::to_string(names.size()) +
                                                                " spec(s) read from " + spec_dir)
                                   : log_line(LogLevel::Fail, "generate_fixtures: verification failed"));
    return report.ok;
}

}
}
}
