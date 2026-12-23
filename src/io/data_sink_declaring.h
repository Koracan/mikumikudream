#pragma once

#include "io/declared_shape.h"
#include "io/data_sink.h"

#include <string>
#include <string_view>
#include <utility>
#include <vector>

namespace mmdm {
namespace io {

//   The sink an operator's declaration is read from: it keeps the name and the kind of every value written and emits
//   nothing, so what a caller is told an answer carries is the shape the answer's own code writes and not a second
//   copy of it kept beside that code.
class DeclaringSink : public DataSink {
  public:
    DeclaringSink() { root_.type = kNone; }
    DeclaringSink(const DeclaringSink &) = delete;
    DeclaringSink &operator=(const DeclaringSink &) = delete;

    bool declaring() const override { return true; }
    DeclaredNode take() && { return std::move(root_); }

    void key(std::string_view name) override {
        auto &parent = current();
        if (parent.type == kNone)
            parent.type = kObject;
        for (auto &field : parent.fields) {
            if (field.name == name) {
                pending_ = &field;
                return;
            }
        }
        pending_ = &parent.fields.emplace_back();
        pending_->name.assign(name);
    }

    void text(std::string_view) override { write(kString); }
    void integer(long long) override { write(kInteger); }
    void number(double) override { write(kNumber); }
    void truth(bool) override { write(kTruth); }
    void null() override { write(kNull); }
    void nullable() override { nullable_ = true; }
    void begin_object() override { frames_.push_back(&write(kObject)); }
    void end_object() override { frames_.pop_back(); }
    void begin_array() override { frames_.push_back(&write(kList)); }
    void end_array() override { frames_.pop_back(); }

    static constexpr const char *kObject = "object";
    static constexpr const char *kList = "list";
    static constexpr const char *kString = "string";
    static constexpr const char *kInteger = "int";
    static constexpr const char *kNumber = "number";
    static constexpr const char *kTruth = "bool";
    static constexpr const char *kNull = "null";
    static constexpr const char *kNone = "none";
    static constexpr const char *kAny = "any";

  private:
    DeclaredNode &current() { return frames_.empty() ? root_ : *frames_.back(); }

    DeclaredNode &next() {
        if (pending_)
            return *std::exchange(pending_, nullptr);
        if (frames_.empty())
            return root_;
        auto &element = current().element;
        if (element.empty())
            element.emplace_back();
        return element.front();
    }

    DeclaredNode &write(std::string_view kind) {
        note_written();
        auto &node = next();
        node.nullable |= std::exchange(nullable_, false) || kind == kNull;
        if (node.type.empty() || node.type == kNone || node.type == kNull)
            node.type = kind;
        else if (kind != kNull && node.type != kind)
            node.type = kAny;
        return node;
    }

    DeclaredNode root_;
    std::vector<DeclaredNode *> frames_;
    DeclaredNode *pending_ = nullptr;
    bool nullable_ = false;
};

}
}
