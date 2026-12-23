#pragma once

#include "core/text_builder.h"
#include "io/data_sink.h"

#include <string>
#include <string_view>
#include <vector>

namespace mmdm {
namespace io {

//   The sink an operator's declaration is read from: it keeps the name and the kind of every value written and emits
//   nothing, so what a caller is told an answer carries is the shape the answer's own code writes and not a second
//   copy of it kept beside that code.
class DeclaringSink : public DataSink {
  public:
    struct Written {
        std::string path;
        std::string type = "null";
        bool nullable = false;
    };

    bool declaring() const override { return true; }

    const std::vector<Written> &written() const { return written_; }

    void key(std::string_view name) override { pending_.assign(name); }
    void text(std::string_view) override { write(kString); }
    void integer(long long) override { write(kInteger); }
    void number(double) override { write(kNumber); }
    void truth(bool) override { write(kTruth); }
    void null() override { write(kNull); }
    void begin_object() override { open(false, kObject); }
    void end_object() override { close(); }
    void begin_array() override { open(true, kList); }
    void end_array() override { close(); }
    void nullable() override { record(value_path(), kUnwritten); }

    static constexpr const char *kObject = "object";
    static constexpr const char *kList = "list";
    static constexpr const char *kString = "string";
    static constexpr const char *kInteger = "int";
    static constexpr const char *kNumber = "number";
    static constexpr const char *kTruth = "bool";
    static constexpr const char *kNull = "null";
    static constexpr const char *kNone = "none";
    static constexpr const char *kAny = "any";
    static constexpr const char *kUnwritten = "";

  private:
    struct Frame {
        bool array = false;
        std::string prefix;
    };

    std::string value_path() const {
        TextBuilder out;
        if (frames_.empty()) {
            if (!pending_.empty())
                out.literal(pending_);
            return out.take();
        }
        const Frame &top = frames_.back();
        out.literal(top.prefix);
        if (top.array) {
            out.literal("[]");
            return out.take();
        }
        if (!pending_.empty()) {
            if (!top.prefix.empty())
                out.literal(".");
            out.literal(pending_);
        }
        return out.take();
    }

    void combine(Written &one, const char *kind) {
        if (kind[0] == '\0') {
            one.nullable = true;
            return;
        }
        if (one.type[0] == '\0') {
            one.type = kind;
            return;
        }
        const bool incoming_null = std::string_view(kind) == kNull;
        if (incoming_null) {
            if (std::string_view(one.type) != kNull)
                one.nullable = true;
            return;
        }
        if (std::string_view(one.type) == kNull) {
            one.type = kind;
            one.nullable = true;
            return;
        }
        if (std::string_view(one.type) != kind)
            one.type = kAny;
    }

    void record(const std::string &path, const char *kind) {
        for (std::size_t at = 0; at < written_.size(); ++at) {
            if (written_[at].path == path) {
                combine(written_[at], kind);
                return;
            }
        }
        written_.push_back(Written{path, kind, kind[0] == '\0' || std::string_view(kind) == kNull});
    }

    void write(const char *kind) {
        note_written();
        record(value_path(), kind);
    }

    void open(bool array, const char *kind) {
        note_written();
        const std::string path = value_path();
        record(path, kind);
        pending_.clear();
        frames_.push_back(Frame{array, path});
    }

    void close() {
        if (!frames_.empty())
            frames_.pop_back();
        pending_.clear();
    }

    std::vector<Written> written_;
    std::vector<Frame> frames_;
    std::string pending_;
};

}
}
