#include "core/merkle.h"

#include <xxhash.h>

#include <cstring>

namespace mmdm {
namespace {

//   One streaming state per thread: an identity call never recurses, so a call allocates nothing.
XXH3_state_t *the_state() {
    thread_local XXH3_state_t *state = XXH3_createState();
    return state;
}

//   XXH3 hands back 128 bits and an identity is 256, so the same bytes are hashed twice under two seeds.
constexpr XXH64_hash_t kSecondSeed = 0x9e3779b97f4a7c15ull;

void write_16(std::uint8_t *out, XXH128_hash_t value) {
    std::memcpy(out, &value.low64, sizeof(value.low64));
    std::memcpy(out + sizeof(value.low64), &value.high64, sizeof(value.high64));
}

}

bool Identity::empty() const {
    for (std::uint8_t byte : bytes) {
        if (byte != 0)
            return false;
    }
    return true;
}

std::string Identity::hex() const {
    static const char *digits = "0123456789abcdef";
    std::string out(64, '0');
    for (std::size_t i = 0; i < bytes.size(); i++) {
        out[i * 2] = digits[bytes[i] >> 4];
        out[i * 2 + 1] = digits[bytes[i] & 0x0fu];
    }
    return out;
}

void CanonicalBytes::u64(std::uint64_t value) {
    char block[8];
    for (int i = 7; i >= 0; i--) {
        block[i] = static_cast<char>(value & 0xffu);
        value >>= 8;
    }
    bytes_.append(block, sizeof(block));
}

void CanonicalBytes::i64(long long value) { u64(static_cast<std::uint64_t>(value)); }

void CanonicalBytes::size(std::size_t value) { u64(static_cast<std::uint64_t>(value)); }

void CanonicalBytes::flag(bool value) { bytes_.push_back(static_cast<char>(value ? 1 : 0)); }

void CanonicalBytes::f32(float value) {
    std::uint32_t bits = 0;
    std::memcpy(&bits, &value, sizeof(bits));
    u64(bits);
}

void CanonicalBytes::vec3(const Vec3 &value) {
    f32(value.x);
    f32(value.y);
    f32(value.z);
}

void CanonicalBytes::vec4(const Vec4 &value) {
    f32(value.x);
    f32(value.y);
    f32(value.z);
    f32(value.w);
}

std::size_t CanonicalBytes::open_a_run() {
    const std::size_t at = bytes_.size();
    bytes_.append(8, '\0');
    return at;
}

void CanonicalBytes::close_the_run(std::size_t at) {
    std::uint64_t length = static_cast<std::uint64_t>(bytes_.size() - at - 8);
    for (int i = 7; i >= 0; i--) {
        bytes_[at + static_cast<std::size_t>(i)] = static_cast<char>(length & 0xffu);
        length >>= 8;
    }
}

void CanonicalBytes::text(const std::string &value) {
    const std::size_t at = open_a_run();
    bytes_.append(value);
    close_the_run(at);
}

void CanonicalBytes::text(const char *value, std::size_t size) {
    const std::size_t at = open_a_run();
    if (size != 0)
        bytes_.append(value, size);
    close_the_run(at);
}

void CanonicalBytes::bytes(const std::vector<std::uint8_t> &value) {
    const std::size_t at = open_a_run();
    if (!value.empty())
        bytes_.append(reinterpret_cast<const char *>(value.data()), value.size());
    close_the_run(at);
}

void CanonicalBytes::u32_stream(const std::vector<std::uint32_t> &value) {
    const std::size_t at = open_a_run();
    for (std::uint32_t word : value) {
        char block[4];
        for (int i = 3; i >= 0; i--) {
            block[i] = static_cast<char>(word & 0xffu);
            word >>= 8;
        }
        bytes_.append(block, sizeof(block));
    }
    close_the_run(at);
}

void CanonicalBytes::identity(const Identity &value) {
    bytes_.append(reinterpret_cast<const char *>(value.bytes.data()), value.bytes.size());
}

Identity merkle_identity(const char *label, const Identity *children, std::size_t child_count,
                         const std::string &payload) {
    const std::size_t label_size = label == nullptr ? 0 : std::strlen(label);
    CanonicalBytes head;
    head.reserve(8 + label_size + 8 + child_count * 32);
    head.text(label == nullptr ? "" : label, label_size);
    head.size(child_count);
    for (std::size_t i = 0; i < child_count; i++)
        head.identity(children[i]);

    const std::size_t head_size = head.value().size();
    XXH3_state_t *state = the_state();
    std::uint8_t wide[32];
    XXH3_128bits_reset(state);
    XXH3_128bits_update(state, head.value().data(), head_size);
    if (!payload.empty())
        XXH3_128bits_update(state, payload.data(), payload.size());
    write_16(wide, XXH3_128bits_digest(state));
    XXH3_128bits_reset_withSeed(state, kSecondSeed);
    XXH3_128bits_update(state, head.value().data(), head_size);
    if (!payload.empty())
        XXH3_128bits_update(state, payload.data(), payload.size());
    write_16(wide + 16, XXH3_128bits_digest(state));

    Identity out;
    std::memcpy(out.bytes.data(), wide, out.bytes.size());
    return out;
}

}
