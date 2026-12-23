#pragma once

#include "io/data_sink.h"
#include "core/text_builder.h"

#include <cstddef>
#include <string>
#include <string_view>
#include <vector>

namespace mmdm {
namespace io {

//   The sink that spells an answer as one JSON value in a buffer of its own: a root scalar or list directly, a root
//   object from its keys, and None as null when nothing was written.
class TextSink : public DataSink {
  public:
    TextSink() { frames_.reserve(8); }

    void key(std::string_view name) override {
        note_written();
        if (frames_.empty()) {
            if (root_started_)
                return;
            root_started_ = true;
            root_implicit_object_ = true;
            text_.push('{');
            frames_.push_back(Frame{false, true});
        }
        Frame &top = frames_.back();
        if (top.array)
            return;
        if (!top.first)
            text_.push(',');
        top.first = false;
        json::append_quoted(text_, name);
        text_.push(':');
        after_key_ = true;
    }
    void text(std::string_view value) override {
        if (!value_start())
            return;
        json::append_quoted(text_, value);
    }
    void integer(long long value) override {
        if (!value_start())
            return;
        json::append_integer(text_, value);
    }
    void number(double value) override {
        if (!value_start())
            return;
        json::append_number(text_, value);
    }
    void truth(bool value) override {
        if (!value_start())
            return;
        text_.literal(value ? "true" : "false");
    }
    void null() override {
        if (!value_start())
            return;
        text_.literal("null");
    }
    void begin_object() override { open(false, '{'); }
    void end_object() override { shut('}'); }
    void begin_array() override { open(true, '['); }
    void end_array() override { shut(']'); }

    std::string_view value() {
        if (root_started_)
            close_implicit_root();
        return root_started_ ? text_.value() : std::string_view("null");
    }
    std::string take() {
        if (!root_started_)
            return "null";
        close_implicit_root();
        return text_.take();
    }

  private:
    struct Frame {
        bool array = false;
        bool first = true;
    };

    bool value_start() {
        note_written();
        if (frames_.empty()) {
            if (root_started_)
                return false;
            root_started_ = true;
            return true;
        }
        Frame &top = frames_.back();
        if (after_key_) {
            after_key_ = false;
            return true;
        }
        if (!top.first)
            text_.push(',');
        top.first = false;
        return true;
    }

    void open(bool array, char brace) {
        if (!value_start())
            return;
        text_.push(brace);
        frames_.push_back(Frame{array, true});
    }

    void shut(char close) {
        if (frames_.empty())
            return;
        frames_.pop_back();
        text_.push(close);
        after_key_ = false;
    }

    void close_implicit_root() {
        if (root_implicit_object_ && frames_.size() == 1) {
            text_.push('}');
            frames_.pop_back();
        }
        root_implicit_object_ = false;
    }

    TextBuilder text_;
    std::vector<Frame> frames_;
    bool root_started_ = false;
    bool root_implicit_object_ = false;
    bool after_key_ = false;
};

}
}
