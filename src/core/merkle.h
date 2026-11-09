#pragma once

#include "core/key_types.h"

#include <array>
#include <cstddef>
#include <cstdint>
#include <string>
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
    void u64(std::uint64_t value);
    void i64(long long value);
    void size(std::size_t value);
    void flag(bool value);
    void f32(float value);
    void vec3(const Vec3 &value);
    void vec4(const Vec4 &value);
    void text(const std::string &value);
    //   A label is a literal with its length already known: naming it here keeps that one string out of every
    //   identity's path.
    void text(const char *value, std::size_t size);
    void bytes(const std::vector<std::uint8_t> &value);
    void u32_stream(const std::vector<std::uint32_t> &value);
    void identity(const Identity &value);

    //   Asking for the room a head is going to take keeps the growth of that buffer out of every identity.
    void reserve(std::size_t size) { bytes_.reserve(size); }

    //   open_a_run reserves the length of a run and close_the_run fills it in: runs nest, closes go innermost first.
    std::size_t open_a_run();
    void close_the_run(std::size_t at);

    const std::string &value() const { return bytes_; }

  private:
    std::string bytes_;
};

//   The one place an identity is composed out of a label, the children's identities and the node's own bytes.
//   Nothing else in this repository makes an identity out of parts.
Identity merkle_identity(const char *label, const Identity *children, std::size_t child_count,
                         const std::string &payload);

}
