#include "core/merkle.h"

#include <xxhash.h>

#include <cstring>

namespace mmdm {
namespace {

//   One streaming state per thread: an identity call never recurses, so a call allocates nothing.
XXH3_state_t *state() {
    thread_local XXH3_state_t *handle = XXH3_createState();
    return handle;
}

//   XXH3 hands back 128 bits and an identity is 256, so the same bytes are hashed twice under two seeds.
constexpr XXH64_hash_t kSecondSeed = 0x9e3779b97f4a7c15ull;

void write_16(std::uint8_t *out, XXH128_hash_t value) {
    std::memcpy(out, &value.low64, sizeof(value.low64));
    std::memcpy(out + sizeof(value.low64), &value.high64, sizeof(value.high64));
}

void put_be32(char *at, std::uint32_t value) {
    for (int i = 3; i >= 0; i--) {
        at[i] = static_cast<char>(value & 0xffu);
        value >>= 8;
    }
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

void CanonicalBytes::grow(std::size_t wanted) {
    std::size_t capacity = capacity_ * 2;
    if (capacity < wanted)
        capacity = wanted;
    std::unique_ptr<char[]> grown(new char[capacity]);
    std::memcpy(grown.get(), data(), size_);
    heap_ = std::move(grown);
    capacity_ = capacity;
}

void CanonicalBytes::reserve(std::size_t size) {
    if (size > capacity_)
        grow(size);
}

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
    std::memset(room(8), 0, 8);
    return size_ - 8;
}

void CanonicalBytes::text(std::string_view value) {
    const std::size_t at = open_a_run();
    take(value.data(), value.size());
    close_the_run(at);
}

void CanonicalBytes::bytes(std::span<const std::uint8_t> value) {
    const std::size_t at = open_a_run();
    take(value.data(), value.size());
    close_the_run(at);
}

void CanonicalBytes::u32_stream(std::span<const std::uint32_t> value) {
    const std::size_t at = open_a_run();
    char *out = room(value.size() * 4);
    for (std::uint32_t word : value) {
        put_be32(out, word);
        out += 4;
    }
    close_the_run(at);
}

Identity merkle_identity(const char *label, const Identity *children, std::size_t child_count,
                         std::span<const char> payload) {
    const std::string_view name = label == nullptr ? std::string_view() : std::string_view(label);
    CanonicalBytes head;
    head.reserve(8 + name.size() + 8 + child_count * 32);
    head.text(name);
    head.size(child_count);
    for (std::size_t i = 0; i < child_count; i++)
        head.identity(children[i]);

    const std::span<const char> head_bytes = head.value();
    XXH3_state_t *handle = state();
    std::uint8_t wide[32];
    XXH3_128bits_reset(handle);
    XXH3_128bits_update(handle, head_bytes.data(), head_bytes.size());
    if (!payload.empty())
        XXH3_128bits_update(handle, payload.data(), payload.size());
    write_16(wide, XXH3_128bits_digest(handle));
    XXH3_128bits_reset_withSeed(handle, kSecondSeed);
    XXH3_128bits_update(handle, head_bytes.data(), head_bytes.size());
    if (!payload.empty())
        XXH3_128bits_update(handle, payload.data(), payload.size());
    write_16(wide + 16, XXH3_128bits_digest(handle));

    Identity out;
    std::memcpy(out.bytes.data(), wide, out.bytes.size());
    return out;
}

}
