module;

#include <cstring>
#include <cstdint>
#include <cstddef>
#include <string>

#if defined(_M_X64) || defined(__x86_64__)
#define MMDM_SHA_INTEL_EXTENSIONS 1
#include <immintrin.h>
#if defined(_MSC_VER)
#include <intrin.h>
#endif
#else
#define MMDM_SHA_INTEL_EXTENSIONS 0
#endif

module mmdm.sha256;

namespace mmdm {
namespace {

constexpr std::uint32_t kTable[64] = {
    0x428a2f98u, 0x71374491u, 0xb5c0fbcfu, 0xe9b5dba5u, 0x3956c25bu, 0x59f111f1u, 0x923f82a4u, 0xab1c5ed5u,
    0xd807aa98u, 0x12835b01u, 0x243185beu, 0x550c7dc3u, 0x72be5d74u, 0x80deb1feu, 0x9bdc06a7u, 0xc19bf174u,
    0xe49b69c1u, 0xefbe4786u, 0x0fc19dc6u, 0x240ca1ccu, 0x2de92c6fu, 0x4a7484aau, 0x5cb0a9dcu, 0x76f988dau,
    0x983e5152u, 0xa831c66du, 0xb00327c8u, 0xbf597fc7u, 0xc6e00bf3u, 0xd5a79147u, 0x06ca6351u, 0x14292967u,
    0x27b70a85u, 0x2e1b2138u, 0x4d2c6dfcu, 0x53380d13u, 0x650a7354u, 0x766a0abbu, 0x81c2c92eu, 0x92722c85u,
    0xa2bfe8a1u, 0xa81a664bu, 0xc24b8b70u, 0xc76c51a3u, 0xd192e819u, 0xd6990624u, 0xf40e3585u, 0x106aa070u,
    0x19a4c116u, 0x1e376c08u, 0x2748774cu, 0x34b0bcb5u, 0x391c0cb3u, 0x4ed8aa4au, 0x5b9cca4fu, 0x682e6ff3u,
    0x748f82eeu, 0x78a5636fu, 0x84c87814u, 0x8cc70208u, 0x90befffau, 0xa4506cebu, 0xbef9a3f7u, 0xc67178f2u};

inline std::uint32_t rotr(std::uint32_t value, int bits) { return (value >> bits) | (value << (32 - bits)); }

}

#if MMDM_SHA_INTEL_EXTENSIONS

#if defined(__clang__) || defined(__GNUC__)
#define MMDM_SHA_KERNEL __attribute__((target("sha,ssse3,sse4.1")))
#else
#define MMDM_SHA_KERNEL
#endif

namespace {

//   One group is four rounds plus the message schedule's next two steps: it needs this group's words, the register
//   the next group is built in, and the one that has to be primed three groups ahead.
MMDM_SHA_KERNEL inline void a_sha256_group(int group, const unsigned char *blocks, __m128i byte_reverse, __m128i &abef,
                                           __m128i &cdgh, __m128i &own, __m128i &anchor, __m128i &target) {
    if (group < 4)
        own = _mm_shuffle_epi8(
            _mm_loadu_si128(reinterpret_cast<const __m128i *>(blocks + 16 * static_cast<std::size_t>(group))),
            byte_reverse);
    __m128i round = _mm_add_epi32(own, _mm_loadu_si128(reinterpret_cast<const __m128i *>(kTable + 4 * group)));
    cdgh = _mm_sha256rnds2_epu32(cdgh, abef, round);
    round = _mm_shuffle_epi32(round, 0x0E);
    abef = _mm_sha256rnds2_epu32(abef, cdgh, round);
    if (group >= 3 && group <= 14)
        target = _mm_sha256msg2_epu32(_mm_add_epi32(target, _mm_alignr_epi8(own, anchor, 4)), own);
    if (group >= 1 && group <= 12)
        anchor = _mm_sha256msg1_epu32(anchor, own);
}

//   Two SHA-256 rounds per instruction, one 64-byte block at a time. The state lives as ABEF in one register and
//   CDGH in the other, which is the shape sha256rnds2 takes it in and hands it back.
MMDM_SHA_KERNEL void blocks_with_instructions(std::uint32_t *state, const unsigned char *blocks,
                                              std::size_t block_count) {
    const __m128i byte_reverse = _mm_set_epi64x(0x0c0d0e0f08090a0bLL, 0x0405060700010203LL);
    const __m128i cdab = _mm_shuffle_epi32(_mm_loadu_si128(reinterpret_cast<const __m128i *>(state)), 0xB1);
    const __m128i hgfe = _mm_shuffle_epi32(_mm_loadu_si128(reinterpret_cast<const __m128i *>(state + 4)), 0x1B);
    __m128i abef = _mm_alignr_epi8(cdab, hgfe, 8);
    __m128i cdgh = _mm_blend_epi16(hgfe, cdab, 0xF0);

    for (std::size_t block = 0; block < block_count; ++block) {
        const __m128i abef_before = abef;
        const __m128i cdgh_before = cdgh;
        __m128i m0, m1, m2, m3;
        for (int phase = 0; phase < 4; ++phase) {
            a_sha256_group(4 * phase + 0, blocks, byte_reverse, abef, cdgh, m0, m3, m1);
            a_sha256_group(4 * phase + 1, blocks, byte_reverse, abef, cdgh, m1, m0, m2);
            a_sha256_group(4 * phase + 2, blocks, byte_reverse, abef, cdgh, m2, m1, m3);
            a_sha256_group(4 * phase + 3, blocks, byte_reverse, abef, cdgh, m3, m2, m0);
        }
        abef = _mm_add_epi32(abef, abef_before);
        cdgh = _mm_add_epi32(cdgh, cdgh_before);
        blocks += 64;
    }

    const __m128i feba = _mm_shuffle_epi32(abef, 0x1B);
    const __m128i dchg = _mm_shuffle_epi32(cdgh, 0xB1);
    _mm_storeu_si128(reinterpret_cast<__m128i *>(state), _mm_blend_epi16(feba, dchg, 0xF0));
    _mm_storeu_si128(reinterpret_cast<__m128i *>(state + 4), _mm_alignr_epi8(dchg, feba, 8));
}

bool cpu_has_instructions() {
#if defined(_MSC_VER)
    int registers[4] = {0, 0, 0, 0};
    __cpuid(registers, 0);
    if (registers[0] < 7)
        return false;
    __cpuid(registers, 1);
    const bool ssse3 = (registers[2] & (1 << 9)) != 0;
    const bool sse41 = (registers[2] & (1 << 19)) != 0;
    __cpuidex(registers, 7, 0);
    const bool sha = (registers[1] & (1 << 29)) != 0;
    return ssse3 && sse41 && sha;
#else
    return __builtin_cpu_supports("ssse3") && __builtin_cpu_supports("sse4.1") && __builtin_cpu_supports("sha");
#endif
}

}

#endif

bool sha256_acceleration_available() {
#if MMDM_SHA_INTEL_EXTENSIONS
    static const bool answer = cpu_has_instructions();
    return answer;
#else
    return false;
#endif
}

Sha256::Sha256() : Sha256(sha256_acceleration_available()) {}

Sha256 Sha256::without_acceleration() { return Sha256(false); }

Sha256::Sha256(bool accelerated)
    : h_{0x6a09e667u, 0xbb67ae85u, 0x3c6ef372u, 0xa54ff53au, 0x510e527fu, 0x9b05688cu, 0x1f83d9abu, 0x5be0cd19u},
      buffered_(0), total_bytes_(0), accelerated_(accelerated) {
    std::memset(buffer_, 0, sizeof(buffer_));
}

void Sha256::transform(const unsigned char *block) {
    std::uint32_t w[64];
    for (int i = 0; i < 16; ++i) {
        w[i] = (static_cast<std::uint32_t>(block[i * 4]) << 24) | (static_cast<std::uint32_t>(block[i * 4 + 1]) << 16) |
               (static_cast<std::uint32_t>(block[i * 4 + 2]) << 8) | static_cast<std::uint32_t>(block[i * 4 + 3]);
    }
    for (int i = 16; i < 64; ++i) {
        const std::uint32_t s0 = rotr(w[i - 15], 7) ^ rotr(w[i - 15], 18) ^ (w[i - 15] >> 3);
        const std::uint32_t s1 = rotr(w[i - 2], 17) ^ rotr(w[i - 2], 19) ^ (w[i - 2] >> 10);
        w[i] = w[i - 16] + s0 + w[i - 7] + s1;
    }

    std::uint32_t a = h_[0], b = h_[1], c = h_[2], d = h_[3];
    std::uint32_t e = h_[4], f = h_[5], g = h_[6], hh = h_[7];
    for (int i = 0; i < 64; ++i) {
        const std::uint32_t s1 = rotr(e, 6) ^ rotr(e, 11) ^ rotr(e, 25);
        const std::uint32_t ch = (e & f) ^ (~e & g);
        const std::uint32_t t1 = hh + s1 + ch + kTable[i] + w[i];
        const std::uint32_t s0 = rotr(a, 2) ^ rotr(a, 13) ^ rotr(a, 22);
        const std::uint32_t maj = (a & b) ^ (a & c) ^ (b & c);
        const std::uint32_t t2 = s0 + maj;
        hh = g;
        g = f;
        f = e;
        e = d + t1;
        d = c;
        c = b;
        b = a;
        a = t1 + t2;
    }
    h_[0] += a;
    h_[1] += b;
    h_[2] += c;
    h_[3] += d;
    h_[4] += e;
    h_[5] += f;
    h_[6] += g;
    h_[7] += hh;
}

void Sha256::transform_blocks(const unsigned char *blocks, std::size_t block_count) {
#if MMDM_SHA_INTEL_EXTENSIONS
    if (accelerated_) {
        blocks_with_instructions(h_, blocks, block_count);
        return;
    }
#endif
    for (std::size_t i = 0; i < block_count; ++i)
        transform(blocks + i * 64);
}

void Sha256::update(const void *data, std::size_t size) {
    const auto *bytes = static_cast<const unsigned char *>(data);
    total_bytes_ += size;

    if (buffered_ != 0) {
        const std::size_t take = (64 - buffered_ < size) ? (64 - buffered_) : size;
        std::memcpy(buffer_ + buffered_, bytes, take);
        buffered_ += take;
        bytes += take;
        size -= take;
        if (buffered_ == 64) {
            transform_blocks(buffer_, 1);
            buffered_ = 0;
        }
    }
    if (size >= 64) {
        transform_blocks(bytes, size / 64);
        const std::size_t taken = size - size % 64;
        bytes += taken;
        size -= taken;
    }
    if (size != 0) {
        std::memcpy(buffer_, bytes, size);
        buffered_ = size;
    }
}

void Sha256::digest(std::uint8_t *out) {
    const std::uint64_t bits = total_bytes_ * 8u;

    unsigned char tail[128];
    std::size_t tail_size = 0;
    tail[tail_size++] = 0x80;
    while ((buffered_ + tail_size) % 64 != 56)
        tail[tail_size++] = 0x00;
    for (int i = 7; i >= 0; --i)
        tail[tail_size++] = static_cast<unsigned char>((bits >> (8 * i)) & 0xFFu);

    const unsigned char *cursor = tail;
    std::size_t remaining = tail_size;
    if (buffered_ != 0) {
        const std::size_t take = 64 - buffered_;
        std::memcpy(buffer_ + buffered_, cursor, take);
        transform_blocks(buffer_, 1);
        buffered_ = 0;
        cursor += take;
        remaining -= take;
    }
    if (remaining >= 64) {
        transform_blocks(cursor, remaining / 64);
        const std::size_t taken = remaining - remaining % 64;
        cursor += taken;
        remaining -= taken;
    }

    for (int i = 0; i < 8; ++i) {
        for (int byte = 0; byte < 4; ++byte)
            out[i * 4 + byte] = static_cast<std::uint8_t>((h_[i] >> (24 - byte * 8)) & 0xFFu);
    }
}

std::string Sha256::hex_digest() {
    std::uint8_t bytes[32];
    digest(bytes);
    static const char kHex[] = "0123456789abcdef";
    std::string out;
    out.reserve(64);
    for (std::uint8_t byte : bytes) {
        out.push_back(kHex[byte >> 4]);
        out.push_back(kHex[byte & 0xFu]);
    }
    return out;
}

}
