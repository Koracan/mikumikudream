#include "core/merkle.h"

#include <blake3.h>

#include <cstring>

namespace mmdm {
namespace {

//   The tag is hashed ahead of every identity: a later change of hash ships as a new tag, so an identity from before
//   the change never reads like one from after it.
constexpr char kIdentityVersion[] = "mmdm.identity/2";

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

    blake3_hasher hash;
    blake3_hasher_init(&hash);
    blake3_hasher_update(&hash, kIdentityVersion, sizeof(kIdentityVersion) - 1);
    blake3_hasher_update(&hash, head.value().data(), head.value().size());
    if (!payload.empty())
        blake3_hasher_update(&hash, payload.data(), payload.size());

    Identity out;
    blake3_hasher_finalize(&hash, out.bytes.data(), out.bytes.size());
    return out;
}

}
