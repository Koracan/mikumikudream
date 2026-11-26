#pragma once

#include "io/json_writer.h"

#include <cstddef>
#include <cstring>
#include <memory>
#include <string>
#include <string_view>

namespace mmdm {
namespace io {

//   A text written where it is built: a buffer that starts inline and moves to one heap block that doubles, a cursor, and
//   the writes an answer is made of. Nothing here hands back a std::string to be copied in, so one field costs its own
//   bytes instead of an allocation, a copy and a free -- which is what a reading's answer was paying per cell.
//
//   Every write is inline on purpose: a cell writes its bytes one push at a time, and a call per byte would cost more
//   than the allocation it replaced.
class TextBuilder {
  public:
    TextBuilder() = default;
    TextBuilder(const TextBuilder &) = delete;
    TextBuilder &operator=(const TextBuilder &) = delete;

    TextBuilder &push(char one) {
        if (size_ + 1 > capacity_)
            grow(1);
        data_mut()[size_++] = one;
        return *this;
    }

    TextBuilder &append(const char *bytes, std::size_t count) {
        if (count == 0)
            return *this;
        if (size_ + count > capacity_)
            grow(count);
        std::memcpy(data_mut() + size_, bytes, count);
        size_ += count;
        return *this;
    }

    TextBuilder &literal(std::string_view text) { return append(text.data(), text.size()); }
    TextBuilder &text(std::string_view value) {
        json::append_quoted(*this, value);
        return *this;
    }
    TextBuilder &integer(long long value) {
        json::append_integer(*this, value);
        return *this;
    }
    TextBuilder &number(double value) {
        json::append_number(*this, value);
        return *this;
    }
    TextBuilder &truth(bool value) { return literal(value ? "true" : "false"); }

    std::string_view value() const { return std::string_view(data(), size_); }

    std::string take() { return std::string(data(), size_); }

  private:
    static constexpr std::size_t kInline = 256;

    const char *data() const { return heap_ ? heap_.get() : inline_; }
    char *data_mut() { return heap_ ? heap_.get() : inline_; }

    void grow(std::size_t need) {
        const std::size_t capacity = (size_ + need) * 2;
        std::unique_ptr<char[]> block(new char[capacity]);
        std::memcpy(block.get(), data(), size_);
        heap_ = std::move(block);
        capacity_ = capacity;
    }

    char inline_[kInline] = {};
    std::unique_ptr<char[]> heap_;
    std::size_t capacity_ = kInline;
    std::size_t size_ = 0;
};

inline bool refuse(std::string *problem, const TextBuilder &why) {
    if (problem != nullptr)
        problem->assign(why.value());
    return false;
}

}
}
