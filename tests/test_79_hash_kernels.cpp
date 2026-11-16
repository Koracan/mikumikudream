//   The two hash halves this repository ships, each held against the one thing that can catch it: the SHA-256
//   accelerator against the portable kernel that every CPU without the instructions runs, and the vendored BLAKE3
//   against the vectors its upstream publishes. The two SHA-256 kernels are the one agreement no compiler checks.
#include "core/sha256.h"

#include <blake3.h>

#include <cstdio>
#include <cstring>
#include <string>
#include <vector>

namespace {

constexpr std::size_t kBoundaryLengths[] = {0, 1, 55, 56, 63, 64, 65, 127, 128, 1000, 11569};
constexpr std::size_t kRandomLengths[] = {2, 3, 258, 1024, 4096};
constexpr std::size_t kSplitAt[] = {1, 7, 63, 64, 65};

std::vector<unsigned char> pseudo_random_bytes(std::size_t size, unsigned long long seed) {
    std::vector<unsigned char> out(size);
    for (std::size_t i = 0; i < size; i++) {
        seed = seed * 6364136223846793005ull + 1442695040888963407ull;
        out[i] = static_cast<unsigned char>(seed >> 33);
    }
    return out;
}

std::string hex_of(const unsigned char *bytes, std::size_t size) {
    static const char *digits = "0123456789abcdef";
    std::string out;
    out.reserve(size * 2);
    for (std::size_t i = 0; i < size; i++) {
        out.push_back(digits[bytes[i] >> 4]);
        out.push_back(digits[bytes[i] & 0x0fu]);
    }
    return out;
}

std::string sha256_of(bool accelerated, const std::vector<unsigned char> &bytes) {
    mmdm::Sha256 hash = accelerated ? mmdm::Sha256() : mmdm::Sha256::without_acceleration();
    if (!bytes.empty())
        hash.update(bytes.data(), bytes.size());
    return hash.hex_digest();
}

std::string sha256_of_in_two(bool accelerated, const std::vector<unsigned char> &bytes, std::size_t at) {
    mmdm::Sha256 hash = accelerated ? mmdm::Sha256() : mmdm::Sha256::without_acceleration();
    hash.update(bytes.data(), at);
    hash.update(bytes.data() + at, bytes.size() - at);
    return hash.hex_digest();
}

int judge_sha256() {
    std::printf("[HASH] sha256: this CPU has the instructions: %s\n",
                mmdm::sha256_acceleration_available() ? "yes" : "no (both kernels are the portable one here)");
    int failures = 0;
    std::size_t checked = 0;
    for (std::size_t length : kBoundaryLengths) {
        const std::vector<unsigned char> bytes = pseudo_random_bytes(length, 17 + length);
        const std::string accelerated = sha256_of(true, bytes);
        const std::string portable = sha256_of(false, bytes);
        checked++;
        if (accelerated != portable) {
            failures++;
            std::printf("[RED] sha256 %zu B: the accelerated kernel says %s, the portable one says %s\n", length,
                        accelerated.c_str(), portable.c_str());
        } else {
            std::printf("[HASH] sha256 %zu B: %s (both kernels)\n", length, accelerated.c_str());
        }
    }
    for (std::size_t length : kRandomLengths) {
        const std::vector<unsigned char> bytes = pseudo_random_bytes(length, 991 + length);
        const std::string accelerated = sha256_of(true, bytes);
        const std::string portable = sha256_of(false, bytes);
        checked++;
        if (accelerated != portable) {
            failures++;
            std::printf("[RED] sha256 %zu random bytes: accelerated %s, portable %s\n", length, accelerated.c_str(),
                        portable.c_str());
        } else {
            std::printf("[HASH] sha256 %zu random bytes: %s (both kernels)\n", length, accelerated.c_str());
        }
    }
    for (std::size_t at : kSplitAt) {
        const std::size_t length = 1000;
        const std::vector<unsigned char> bytes = pseudo_random_bytes(length, 4242 + at);
        const std::string accelerated = sha256_of_in_two(true, bytes, at);
        const std::string portable = sha256_of_in_two(false, bytes, at);
        const std::string one_shot = sha256_of(false, bytes);
        checked++;
        if (accelerated != portable || portable != one_shot) {
            failures++;
            std::printf("[RED] sha256 %zu B fed as %zu + %zu: accelerated %s, portable %s, one shot %s\n", length, at,
                        length - at, accelerated.c_str(), portable.c_str(), one_shot.c_str());
        } else {
            std::printf("[HASH] sha256 %zu B fed as %zu + %zu: %s (both kernels, one shot too)\n", length, at,
                        length - at, accelerated.c_str());
        }
    }
    if (failures != 0) {
        std::printf("[RED] sha256: %d of %zu comparisons disagree\n", failures, checked);
        return 1;
    }
    std::printf("[OK] sha256: %zu comparisons, the two kernels agree byte for byte\n", checked);
    return 0;
}

struct ABlake3Vector {
    std::size_t size;
    const char *hash;
};

//   The input of every published vector is the repeating sequence 0, 1, ... 249, 250, and the hash is the first 32
//   bytes of its extended output.
constexpr ABlake3Vector kBlake3Vectors[] = {
    {0, "af1349b9f5f9a1a6a0404dea36dcc9499bcb25c9adc112b7cc9a93cae41f3262"},
    {64, "4eed7141ea4a5cd4b788606bd23f46e212af9cacebacdc7d1f4c6dc7f2511b98"},
    {1023, "10108970eeda3eb932baac1428c7a2163b0e924c9a9e25b35bba72b28f70bd11"},
    {1024, "42214739f095a406f3fc83deb889744ac00df831c10daa55189b5d121c855af7"},
};

int judge_blake3() {
    int failures = 0;
    for (const ABlake3Vector &vector : kBlake3Vectors) {
        std::vector<unsigned char> input(vector.size);
        for (std::size_t i = 0; i < vector.size; i++)
            input[i] = static_cast<unsigned char>(i % 251);
        blake3_hasher hasher;
        blake3_hasher_init(&hasher);
        if (!input.empty())
            blake3_hasher_update(&hasher, input.data(), input.size());
        unsigned char digest[BLAKE3_OUT_LEN];
        blake3_hasher_finalize(&hasher, digest, sizeof(digest));
        const std::string actual = hex_of(digest, sizeof(digest));
        if (actual != vector.hash) {
            failures++;
            std::printf("[RED] blake3 %zu B: the vector says %s, the vendored code says %s\n", vector.size, vector.hash,
                        actual.c_str());
        } else {
            std::printf("[HASH] blake3 %zu B: %s (the published vector)\n", vector.size, actual.c_str());
        }
    }
    if (failures != 0) {
        std::printf("[RED] blake3: %d of %zu vectors disagree\n", failures,
                    sizeof(kBlake3Vectors) / sizeof(kBlake3Vectors[0]));
        return 1;
    }
    std::printf("[OK] blake3: %zu published vectors, the vendored code reproduces every one\n",
                sizeof(kBlake3Vectors) / sizeof(kBlake3Vectors[0]));
    return 0;
}

}

int main(int argc, char **argv) {
    std::string section;
    for (int i = 1; i < argc; i++)
        section = argv[i];
    if (section == "sha256")
        return judge_sha256();
    if (section == "blake3")
        return judge_blake3();
    const int sha256 = judge_sha256();
    const int blake3 = judge_blake3();
    return sha256 != 0 || blake3 != 0 ? 1 : 0;
}
