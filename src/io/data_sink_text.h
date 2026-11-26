#pragma once

#include "io/data_sink.h"
#include "core/text_builder.h"

#include <cstddef>
#include <string>
#include <string_view>
#include <vector>

namespace mmdm {
namespace io {

//   The sink that spells an answer as one JSON object in a buffer of its own: the command line, the tests and a human
//   reading. Its keys are the names an operator wrote, so a reader sees the same shape the other sinks hand over typed.
class TextSink : public DataSink {
  public:
    TextSink() { frames_.reserve(8); }

    void key(std::string_view name) override {
        separate();
        json::append_quoted(text_, name);
        text_.push(':');
        after_key_ = true;
    }
    void text(std::string_view value) override {
        separate();
        json::append_quoted(text_, value);
    }
    void integer(long long value) override {
        separate();
        json::append_integer(text_, value);
    }
    void number(double value) override {
        separate();
        json::append_number(text_, value);
    }
    void truth(bool value) override {
        separate();
        text_.literal(value ? "true" : "false");
    }
    void null() override {
        separate();
        text_.literal("null");
    }
    void begin_object() override {
        separate();
        text_.push('{');
        open(false);
    }
    void end_object() override { shut('}'); }
    void begin_array() override {
        separate();
        text_.push('[');
        open(true);
    }
    void end_array() override { shut(']'); }

    std::string_view value() {
        if (root_open_)
            text_.push('}');
        root_open_ = false;
        return text_.value();
    }
    std::string take() {
        value();
        return text_.take();
    }

  private:
    struct Frame {
        bool array = false;
        bool first = true;
    };

    void separate() {
        note_written();
        if (!root_started_) {
            root_started_ = true;
            root_open_ = true;
            text_.push('{');
            frames_.push_back(Frame{});
        }
        if (frames_.empty())
            return;
        if (after_key_) {
            after_key_ = false;
            return;
        }
        if (!frames_.back().first)
            text_.push(',');
        frames_.back().first = false;
    }

    void open(bool array) { frames_.push_back(Frame{array, true}); }

    void shut(char close) {
        if (frames_.empty())
            return;
        frames_.pop_back();
        text_.push(close);
        if (frames_.empty())
            root_open_ = false;
    }

    TextBuilder text_;
    std::vector<Frame> frames_;
    bool root_started_ = false;
    bool root_open_ = false;
    bool after_key_ = false;
};

}
}
