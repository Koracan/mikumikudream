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
        const char *type = "null";
    };

    bool declaring() const override { return true; }

    const std::vector<Written> &written() const { return written_; }

    void key(std::string_view name) override { pending_.assign(name); }
    void text(std::string_view) override { note(kString); }
    void integer(long long) override { note(kInteger); }
    void number(double) override { note(kNumber); }
    void truth(bool) override { note(kTruth); }
    void null() override { note(kNull); }
    void begin_object() override { frames_.push_back(Frame{false, note(kObject)}); }
    void end_object() override { drop(); }
    void begin_array() override {
        const std::string at = note(kList);
        frames_.push_back(Frame{true, TextBuilder().literal(at).literal("[]").take()});
    }
    void end_array() override { drop(); }

    static constexpr const char *kObject = "object";
    static constexpr const char *kList = "list";
    static constexpr const char *kString = "string";
    static constexpr const char *kInteger = "int";
    static constexpr const char *kNumber = "number";
    static constexpr const char *kTruth = "bool";
    static constexpr const char *kNull = "null";

  private:
    struct Frame {
        bool array = false;
        std::string child;
    };

    std::string note(const char *kind) {
        note_written();
        std::string path = frames_.empty() ? std::string() : frames_.back().child;
        if (!pending_.empty())
            path += (path.empty() ? "" : ".") + pending_;
        pending_.clear();
        for (const Written &one : written_) {
            if (one.path == path)
                return path;
        }
        written_.push_back(Written{std::move(path), kind});
        return written_.back().path;
    }

    void drop() {
        if (!frames_.empty())
            frames_.pop_back();
    }

    std::vector<Written> written_;
    std::vector<Frame> frames_;
    std::string pending_;
};

}
}
