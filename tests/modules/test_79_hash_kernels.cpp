//   The one agreement no compiler checks: the SHA-256 accelerator against the portable kernel every CPU without
//   the instructions runs.
#include "core/sha256.h"

#include <cstdio>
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

}

int main() { return judge_sha256(); }
