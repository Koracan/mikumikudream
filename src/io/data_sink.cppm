module;

#include <span>
#include <string>
#include <string_view>
#include <utility>
#include <vector>

export module mmdm.data_sink;

export namespace mmdm {
namespace io {

//   A sink an answer's typed values are written into. The consumer supplies it before the call and keeps the object it
//   built, so the answer path builds no text and a number never becomes digits that the other side has to read back.
//   One root value: a write with no key is that scalar or list, and writing nothing is None.
class DataSink {
  public:
    virtual ~DataSink() = default;

    virtual void key(std::string_view name) = 0;
    virtual void text(std::string_view value) = 0;
    virtual void integer(long long value) = 0;
    virtual void number(double value) = 0;
    virtual void truth(bool value) = 0;
    virtual void null() = 0;
    virtual void begin_object() = 0;
    virtual void end_object() = 0;
    virtual void begin_array() = 0;
    virtual void end_array() = 0;

    //   A declaration marker: the value at this position may also be None. Runtime sinks ignore it and write no event.
    virtual void nullable() {}

    //   Whether this sink keeps the names and kinds of what is written and nothing else, so a writer can tell a
    //   declaration from the answer it declares.
    virtual bool declaring() const { return false; }

    //   Whether this call wrote anything at all: an answer that carries no data writes nothing into any sink.
    bool wrote() const { return wrote_; }

  protected:
    void note_written() { wrote_ = true; }

  private:
    bool wrote_ = false;
};

//   The sink of a call whose answer nobody reads: the window reads the session and never the answer.
class NullSink : public DataSink {
  public:
    void key(std::string_view) override {}
    void text(std::string_view) override {}
    void integer(long long) override {}
    void number(double) override {}
    void truth(bool) override {}
    void null() override {}
    void begin_object() override {}
    void end_object() override {}
    void begin_array() override {}
    void end_array() override {}
};

inline NullSink &null_sink() {
    static NullSink sink;
    return sink;
}

//   The elements of a list an answer carries, as the writer that writes them walks them: the list the call gave, or
//   the one element a declaration stands on when the call left the list empty, so a list of objects declares its keys.
template <class Element> std::span<const Element> elements(const std::vector<Element> &given, bool declaring) {
    if (!given.empty() || !declaring)
        return given;
    static const Element one{};
    return std::span<const Element>(&one, 1);
}

//   One value of a declared shape, at any depth: its name when it is a key, the kind of value it holds, whether it may
//   also be null, the keys inside it when it holds an object, and its element when it holds a list.
struct DeclaredNode {
    std::string name;
    std::string type;
    bool nullable = false;
    std::vector<DeclaredNode> fields;
    std::vector<DeclaredNode> element;
};

//   The Python word one declared kind is spelled with, so the module, its stub and the answer's own help page take the
//   word from the declaration instead of keeping a table beside it.
std::string python_type_name(const std::string &declared);

//   A declared shape read as the flat Python expression a reader of an answer reads: the keys of an object between
//   braces, a list as list[...] and a nullable value with ' | None' after it.
std::string declared_python_expression(const DeclaredNode &root);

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
