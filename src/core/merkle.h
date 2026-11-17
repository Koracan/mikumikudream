#pragma once

#include "core/key_types.h"

#include <array>
#include <cstddef>
#include <cstdint>
#include <cstring>
#include <memory>
#include <string>
#include <string_view>
#include <vector>

namespace mmdm {

//   A value's identity: 32 bytes that depend on every byte the value is made of, and on nothing else.
struct Identity {
    std::array<std::uint8_t, 32> bytes{};

    bool operator==(const Identity &other) const { return bytes == other.bytes; }
    bool operator!=(const Identity &other) const { return !(*this == other); }
    bool empty() const;
    std::string hex() const;
};

//   The one byte convention this repository hashes a value with: 8-byte big-endian integers, floats by bit
//   pattern, text and byte runs behind an 8-byte length. A nested run back-patches its own length, so nesting
//   costs no copy and the same bytes come out whatever the nesting order.
class CanonicalBytes {
  public:
    CanonicalBytes() = default;
    CanonicalBytes(CanonicalBytes &&) = default;
    CanonicalBytes &operator=(CanonicalBytes &&) = default;
    CanonicalBytes(const CanonicalBytes &) = delete;
    CanonicalBytes &operator=(const CanonicalBytes &) = delete;

    void u64(std::uint64_t value) { put_be64(room(8), value); }
    void i64(long long value) { u64(static_cast<std::uint64_t>(value)); }
    void size(std::size_t value) { u64(static_cast<std::uint64_t>(value)); }
    void flag(bool value) { *room(1) = static_cast<char>(value ? 1 : 0); }
    void f32(float value);
    void vec3(const Vec3 &value);
    void vec4(const Vec4 &value);
    void text(std::string_view value);
    void bytes(const std::uint8_t *data, std::size_t size);
    void bytes(const std::vector<std::uint8_t> &value) { bytes(value.data(), value.size()); }
    void u32_stream(const std::vector<std::uint32_t> &value);
    void identity(const Identity &value) { take(value.bytes.data(), value.bytes.size()); }

    //   Asking for the room a head is going to take keeps the growth of that buffer out of every identity.
    void reserve(std::size_t size);

    //   open_a_run reserves the length of a run and close_the_run fills it in: runs nest, closes go innermost first.
    std::size_t open_a_run();
    void close_the_run(std::size_t at) { put_be64(data() + at, static_cast<std::uint64_t>(size_ - at - 8)); }

    std::string_view value() const { return std::string_view(data(), size_); }

  private:
    //   The payload of one leaf is about 5 KB, so this buffer starts on the stack and moves to the heap once; a
    //   write is then a store, with no capacity check per append and no reallocation per run. The writes live in
    //   this header because an out-of-line append costs more than the bytes it copies.
    static constexpr std::size_t kInline = 256;

    char *data() { return heap_ != nullptr ? heap_.get() : inline_.data(); }
    const char *data() const { return heap_ != nullptr ? heap_.get() : inline_.data(); }
    char *room(std::size_t size) {
        if (size_ + size > capacity_)
            grow(size_ + size);
        char *at = data() + size_;
        size_ += size;
        return at;
    }
    void take(const void *source, std::size_t size) {
        if (size != 0)
            std::memcpy(room(size), source, size);
    }
    void grow(std::size_t wanted);

    static void put_be64(char *at, std::uint64_t value) {
        for (int i = 7; i >= 0; i--) {
            at[i] = static_cast<char>(value & 0xffu);
            value >>= 8;
        }
    }

    std::array<char, kInline> inline_{};
    std::unique_ptr<char[]> heap_;
    std::size_t size_ = 0;
    std::size_t capacity_ = kInline;
};

//   The one place an identity is composed out of a label, the children's identities and the node's own bytes.
//   Nothing else in this repository makes an identity out of parts.
Identity merkle_identity(const char *label, const Identity *children, std::size_t child_count,
                         std::string_view payload);

}
