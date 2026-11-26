#include "format/project_codec.h"

#include "core/text_builder.h"
#include "format/project_format.h"
#include "format/project_layout.h"

#include <zlib.h>

#include <cstdint>
#include <cstring>
#include <string>
#include <string_view>
#include <utility>
#include <vector>

namespace mmdm {
namespace format {

namespace {

//   The first eight bytes say which encoding this is before any number does: a file whose bytes are not these is read
//   as text, and a text file can never start with them because its first byte is '{'.
constexpr unsigned char kMagic[8] = {0x4D, 0x4D, 0x44, 0x4D, 0x50, 0x52, 0x4A, 0x00};
constexpr std::size_t kHeaderBytes = 13;
constexpr unsigned char kStored = 0;
constexpr unsigned char kDeflated = 1;

void append_varint(std::string *out, std::uint64_t value) {
    while (value >= 0x80) {
        out->push_back(static_cast<char>((value & 0x7F) | 0x80));
        value >>= 7;
    }
    out->push_back(static_cast<char>(value));
}

void append_zigzag(std::string *out, long long value) {
    const auto held = static_cast<std::uint64_t>(value);
    append_varint(out, (held << 1) ^ (std::uint64_t{0} - (held >> 63)));
}

void append_bits(std::string *out, float value) {
    std::uint32_t bits = 0;
    std::memcpy(&bits, &value, sizeof(bits));
    for (int shift = 0; shift < 32; shift += 8)
        out->push_back(static_cast<char>((bits >> shift) & 0xFF));
}

void append_presence(std::string *out, const std::vector<char> &present, std::size_t rows) {
    for (std::size_t first = 0; first < rows; first += 8) {
        unsigned char byte = 0;
        for (std::size_t bit = 0; bit < 8 && first + bit < rows; bit++) {
            if (present[first + bit] != 0)
                byte = static_cast<unsigned char>(byte | (1u << bit));
        }
        out->push_back(static_cast<char>(byte));
    }
}

//   One place in the body: an object keeps a buffer per row so its presence bits can be written before the rows that
//   are there, and an array or the document keeps one buffer for everything it holds.
struct Scope {
    bool object = false;
    //   How many this level holds: a structure's rows, or an array's elements.
    std::size_t held = 0;
    std::size_t row = 0;
    std::vector<char> present;
    std::vector<std::string> written;
    std::string body;
};

class BinaryEncoder : public Encoder {
  public:
    bool begin_document() override { return true; }
    bool end_document() override { return true; }

    bool begin_object(const Path &at, std::size_t rows) override {
        target(at);
        Scope scope;
        scope.object = true;
        scope.held = rows;
        scope.row = at.row();
        scope.present.assign(rows, 0);
        scope.written.resize(rows);
        scopes_.push_back(std::move(scope));
        return true;
    }

    bool end_object() override {
        const Scope scope = std::move(scopes_.back());
        scopes_.pop_back();
        std::string body;
        append_presence(&body, scope.present, scope.held);
        for (std::size_t row = 0; row < scope.held; row++) {
            if (scope.present[row] != 0)
                body += scope.written[row];
        }
        finish(std::move(body), scope.row);
        return true;
    }

    bool begin_array(const Path &at, std::size_t count) override { return open_container(at, count); }

    bool end_array() override { return close_container(); }

    bool begin_inline_array(const Path &at, std::size_t) override {
        target(at);
        return true;
    }

    bool end_inline_array() override { return true; }

    bool integer(const Path &at, long long value) override {
        append_zigzag(&target(at), value);
        return true;
    }

    bool real(const Path &at, float value) override {
        append_bits(&target(at), value);
        return true;
    }

    bool flag(const Path &at, bool value) override {
        target(at).push_back(static_cast<char>(value ? 1 : 0));
        return true;
    }

    bool text(const Path &at, const std::string &bytes) override { return write_bytes(at, bytes); }

    bool bytes(const Path &at, std::string_view bytes) override { return write_bytes(at, bytes); }

    bool named(const Path &at, const ClosedSet &names, int ordinal) override {
        if (ordinal < 0 || static_cast<std::size_t>(ordinal) >= names.count) {
            error_ = TextBuilder()
                         .literal("internal error: the row '")
                         .literal(at.text())
                         .literal("' holds an ordinal its closed set does not name")
                         .take();
            return false;
        }
        target(at).push_back(static_cast<char>(ordinal));
        return true;
    }

    bool leaves_defaults_out() const override { return true; }

    void refuse(std::string why) override { error_ = std::move(why); }

    const std::string &error() const override { return error_; }

    //   What the walk left: the whole body, with every object's presence bits in front of its rows.
    std::string take_body() { return std::move(at_); }

  private:
    bool open_container(const Path &at, std::size_t count) {
        target(at);
        Scope scope;
        scope.body.reserve(16);
        scope.held = count;
        scope.row = at.row();
        scopes_.push_back(std::move(scope));
        return true;
    }

    bool close_container() {
        const Scope scope = std::move(scopes_.back());
        scopes_.pop_back();
        std::string out;
        append_varint(&out, scope.held);
        out += scope.body;
        finish(std::move(out), scope.row);
        return true;
    }

    std::string &target(const Path &at) {
        if (scopes_.empty())
            return at_;
        Scope &scope = scopes_.back();
        if (!scope.object)
            return scope.body;
        if (at.row() >= scope.present.size()) {
            error_ = TextBuilder()
                         .literal("internal error: the row '")
                         .literal(at.text())
                         .literal("' is past the rows its structure has")
                         .take();
            return scope.body;
        }
        scope.present[at.row()] = 1;
        return scope.written[at.row()];
    }

    bool write_bytes(const Path &at, std::string_view bytes) {
        std::string &out = target(at);
        append_varint(&out, bytes.size());
        out.append(bytes.data(), bytes.size());
        return true;
    }

    //   What a finished structure wrote belongs to the row that opened it: the document holds it, an array appends it
    //   to the elements it already holds, and an object keeps it in the row's own buffer until its presence bits are
    //   known.
    void finish(std::string body, std::size_t row) {
        if (scopes_.empty()) {
            at_ += body;
            return;
        }
        Scope &parent = scopes_.back();
        if (!parent.object) {
            parent.body += body;
            return;
        }
        parent.written[row] += body;
    }

    std::vector<Scope> scopes_;
    std::string at_;
    std::string error_;
};

class BinaryDecoder : public Decoder {
  public:
    explicit BinaryDecoder(std::string_view body) : body_(body) {}

    bool begin_document() override { return true; }

    bool end_document() override {
        if (at_ != body_.size()) {
            error_ = TextBuilder()
                         .literal("the body ends at byte ")
                         .integer(static_cast<long long>(body_.size()))
                         .literal(" and the document stopped at byte ")
                         .integer(static_cast<long long>(at_))
                         .literal(": the file carries ")
                         .integer(static_cast<long long>(body_.size() - at_))
                         .literal(" byte(s) past its end")
                         .take();
            return false;
        }
        return true;
    }

    bool begin_object(const Path &at, std::size_t rows) override {
        const std::size_t count = (rows + 7) / 8;
        if (!room(count, at))
            return false;
        Scope scope;
        scope.object = true;
        scope.present.assign(rows, 0);
        for (std::size_t bit = 0; bit < rows; bit++) {
            const auto byte = static_cast<unsigned char>(body_[at_ + bit / 8]);
            scope.present[bit] = ((byte >> (bit % 8)) & 1u) != 0 ? 1 : 0;
        }
        at_ += count;
        scopes_.push_back(std::move(scope));
        return true;
    }

    bool end_object(const Path &at) override {
        (void)at;
        scopes_.pop_back();
        return true;
    }

    bool begin_array(const Path &at, std::size_t *count) override {
        std::uint64_t held = 0;
        if (!read_varint(at, &held))
            return false;
        if (held > (1ull << 32)) {
            error_ = TextBuilder()
                         .literal("the field '")
                         .literal(at.text())
                         .literal("' says it holds ")
                         .integer(static_cast<long long>(held))
                         .literal(" elements: no array here is that long")
                         .take();
            return false;
        }
        *count = static_cast<std::size_t>(held);
        scopes_.push_back(Scope{});
        return true;
    }

    bool end_array() override {
        scopes_.pop_back();
        return true;
    }

    bool begin_inline_array(const Path &at, std::size_t) override {
        (void)at;
        return true;
    }

    bool end_inline_array() override { return true; }

    bool integer(const Path &at, const Rules &rules, long long *out) override {
        std::uint64_t held = 0;
        if (!read_varint(at, &held))
            return false;
        const auto value = static_cast<long long>((held >> 1) ^ (std::uint64_t{0} - (held & 1)));
        if (!check_integer(at, value, rules, &error_))
            return false;
        *out = value;
        return true;
    }

    bool real(const Path &at, const Rules &rules, float *out) override {
        if (!room(4, at))
            return false;
        std::uint32_t bits = 0;
        for (int shift = 0; shift < 32; shift += 8)
            bits |= static_cast<std::uint32_t>(static_cast<unsigned char>(body_[at_ + shift / 8])) << shift;
        at_ += 4;
        float value = 0.0f;
        std::memcpy(&value, &bits, sizeof(value));
        if (!check_real(at, value, rules, &error_))
            return false;
        *out = value;
        return true;
    }

    bool flag(const Path &at, bool *out) override {
        if (!room(1, at))
            return false;
        const auto held = static_cast<unsigned char>(body_[at_++]);
        if (held > 1) {
            error_ = TextBuilder()
                         .literal("the field '")
                         .literal(at.text())
                         .literal("' says ")
                         .integer(static_cast<long long>(held))
                         .literal(", and a flag is one byte (0 or 1)")
                         .take();
            return false;
        }
        *out = held != 0;
        return true;
    }

    bool text(const Path &at, std::string *out) override { return read_bytes(at, out); }

    bool bytes(const Path &at, std::string *out) override { return read_bytes(at, out); }

    bool named(const Path &at, const ClosedSet &names, int *ordinal) override {
        if (!room(1, at))
            return false;
        const auto held = static_cast<unsigned char>(body_[at_++]);
        if (held >= names.count) {
            error_ = TextBuilder()
                         .literal("the field '")
                         .literal(at.text())
                         .literal("' says ")
                         .integer(static_cast<long long>(held))
                         .literal(", and this member names ")
                         .integer(static_cast<long long>(names.count))
                         .literal(" value(s)")
                         .take();
            return false;
        }
        *ordinal = static_cast<int>(held);
        return true;
    }

    //   A row the writer left out is absent, and the reader keeps the value the member already holds. A row past the
    //   bits this structure read is an error the next read reports: answering "absent" here would drop it silently.
    bool present(const Path &at) override {
        if (scopes_.empty() || !scopes_.back().object)
            return true;
        const std::vector<char> &present = scopes_.back().present;
        if (at.row() >= present.size()) {
            error_ = TextBuilder()
                         .literal("internal error: the row '")
                         .literal(at.text())
                         .literal("' is past the rows its structure has")
                         .take();
            return true;
        }
        return present[at.row()] != 0;
    }

    void refuse(std::string why) override { error_ = std::move(why); }

    const std::string &error() const override { return error_; }

  private:
    bool room(std::size_t count, const Path &at) {
        if (body_.size() - at_ < count) {
            error_ = TextBuilder()
                         .literal("the file stops in the middle of '")
                         .literal(at.text())
                         .literal("': it carries ")
                         .integer(static_cast<long long>(body_.size() - at_))
                         .literal(" byte(s) where ")
                         .integer(static_cast<long long>(count))
                         .literal(" are needed")
                         .take();
            return false;
        }
        return true;
    }

    bool read_varint(const Path &at, std::uint64_t *out) {
        std::uint64_t value = 0;
        for (int shift = 0; shift < 64; shift += 7) {
            if (!room(1, at))
                return false;
            const auto byte = static_cast<unsigned char>(body_[at_++]);
            value |= static_cast<std::uint64_t>(byte & 0x7F) << shift;
            if ((byte & 0x80) == 0) {
                *out = value;
                return true;
            }
        }
        error_ = TextBuilder()
                     .literal("the number at '")
                     .literal(at.text())
                     .literal("' does not end: a varint holds at most ten bytes")
                     .take();
        return false;
    }

    bool read_bytes(const Path &at, std::string *out) {
        std::uint64_t count = 0;
        if (!read_varint(at, &count))
            return false;
        if (count > body_.size() - at_) {
            error_ = TextBuilder()
                         .literal("the field '")
                         .literal(at.text())
                         .literal("' says ")
                         .integer(static_cast<long long>(count))
                         .literal(" byte(s) and the file holds ")
                         .integer(static_cast<long long>(body_.size() - at_))
                         .literal(" past this point")
                         .take();
            return false;
        }
        out->assign(body_.data() + at_, static_cast<std::size_t>(count));
        at_ += static_cast<std::size_t>(count);
        return true;
    }

    std::string_view body_;
    std::size_t at_ = 0;
    std::vector<Scope> scopes_;
    std::string error_;
};

bool deflate_body(std::string_view body, std::string *out, std::string *error) {
    uLongf size = compressBound(static_cast<uLong>(body.size()));
    out->resize(size);
    const int taken =
        compress2(reinterpret_cast<Bytef *>(out->data()), &size, reinterpret_cast<const Bytef *>(body.data()),
                  static_cast<uLong>(body.size()), Z_DEFAULT_COMPRESSION);
    if (taken != Z_OK) {
        *error = TextBuilder().literal("compressing the body failed with zlib's code ").integer(taken).take();
        return false;
    }
    out->resize(size);
    return true;
}

bool inflate_body(std::string_view body, std::string *out, std::string *error) {
    z_stream stream{};
    if (inflateInit(&stream) != Z_OK) {
        *error = "starting the decompressor failed";
        return false;
    }
    stream.next_in = reinterpret_cast<Bytef *>(const_cast<char *>(body.data()));
    stream.avail_in = static_cast<uInt>(body.size());
    char window[1 << 16];
    while (true) {
        stream.next_out = reinterpret_cast<Bytef *>(window);
        stream.avail_out = sizeof(window);
        const int answer = inflate(&stream, Z_NO_FLUSH);
        out->append(window, sizeof(window) - stream.avail_out);
        if (answer == Z_STREAM_END)
            break;
        if (answer != Z_OK) {
            inflateEnd(&stream);
            *error = TextBuilder()
                         .literal("the compressed body is not readable (zlib's code ")
                         .integer(answer)
                         .literal(")")
                         .take();
            return false;
        }
        if (stream.avail_out != 0) {
            inflateEnd(&stream);
            *error = "the compressed body stops before its stream ends";
            return false;
        }
    }
    const auto left = static_cast<std::size_t>(stream.avail_in);
    inflateEnd(&stream);
    if (left != 0) {
        *error = TextBuilder()
                     .literal("the file carries ")
                     .integer(static_cast<long long>(left))
                     .literal(" byte(s) past the end of its compressed body")
                     .take();
        return false;
    }
    return true;
}

std::string header_of(unsigned char compression) {
    std::string out;
    out.append(reinterpret_cast<const char *>(kMagic), sizeof(kMagic));
    const std::string number(format_number());
    for (std::size_t index = 0; index < 4; index++) {
        const int high = number[index * 2] <= '9' ? number[index * 2] - '0' : number[index * 2] - ('a' - 10);
        const int low = number[index * 2 + 1] <= '9' ? number[index * 2 + 1] - '0' : number[index * 2 + 1] - ('a' - 10);
        out.push_back(static_cast<char>((high << 4) | low));
    }
    out.push_back(static_cast<char>(compression));
    return out;
}

std::string number_of(std::string_view header) {
    std::string out;
    for (std::size_t index = 0; index < 4; index++) {
        const auto byte = static_cast<unsigned char>(header[8 + index]);
        out.push_back(kHexDigits[byte >> 4]);
        out.push_back(kHexDigits[byte & 0xF]);
    }
    return out;
}

std::string compression_name(unsigned char compression) {
    if (compression == kStored)
        return "stored (0)";
    if (compression == kDeflated)
        return "zlib (1)";
    return TextBuilder().integer(compression).take();
}

}

bool read_binary(const std::string &bytes, ProjectDocument *out, std::string *error) {
    if (bytes.size() < kHeaderBytes) {
        *error = TextBuilder()
                     .literal("this file is shorter than the 13 byte header a binary project starts with (")
                     .integer(static_cast<long long>(bytes.size()))
                     .literal(" byte(s))")
                     .take();
        return false;
    }
    const std::string here = number_of(bytes);
    const std::string mine(format_number());
    if (here != mine) {
        *error = TextBuilder()
                     .literal("the file says format '")
                     .literal(here)
                     .literal("' and this build writes and reads '")
                     .literal(mine)
                     .literal("': a format number names one layout, so the file is not read")
                     .take();
        return false;
    }
    const auto compression = static_cast<unsigned char>(bytes[12]);
    std::string body;
    if (compression == kStored)
        body = bytes.substr(kHeaderBytes);
    else if (compression == kDeflated) {
        if (!inflate_body(std::string_view(bytes).substr(kHeaderBytes), &body, error))
            return false;
    } else {
        *error = TextBuilder()
                     .literal("the header says compression ")
                     .literal(compression_name(compression))
                     .literal(", and this build reads stored (0) and zlib (1)")
                     .take();
        return false;
    }
    BinaryDecoder decoder(body);
    if (!read_document(decoder, out)) {
        *error = decoder.error();
        return false;
    }
    if (!decoder.end_document()) {
        *error = decoder.error();
        return false;
    }
    return true;
}

bool write_binary(const ProjectDocument &doc, std::string *out, std::string *error) {
    BinaryEncoder encoder;
    if (!write_document(encoder, doc)) {
        *error = encoder.error();
        return false;
    }
    if (!encoder.end_document()) {
        *error = encoder.error();
        return false;
    }
    std::string body;
    if (!deflate_body(encoder.take_body(), &body, error))
        return false;
    *out = header_of(kDeflated);
    out->append(body);
    return true;
}

}
}
