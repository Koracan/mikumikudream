#include "report/digest.h"

namespace mmdm {

DigestBuilder &DigestBuilder::text(const std::string &text) {
    if (!text.empty())
        hash_.update(text.data(), text.size());
    return *this;
}

DigestBuilder &DigestBuilder::bytes(const std::vector<std::uint8_t> &bytes) {
    if (!bytes.empty())
        hash_.update(bytes.data(), bytes.size());
    return *this;
}

DigestBuilder &DigestBuilder::floats(const float *values, std::size_t count) {
    if (count != 0)
        hash_.update(values, count * sizeof(float));
    return *this;
}

DigestBuilder &DigestBuilder::u32(const std::uint32_t *values, std::size_t count) {
    if (count != 0)
        hash_.update(values, count * sizeof(std::uint32_t));
    return *this;
}

std::string DigestBuilder::hex() { return hash_.hex_digest(); }

std::string sha256_of_text(const std::string &text) { return DigestBuilder().text(text).hex(); }

std::string sha256_of_bytes(const std::vector<std::uint8_t> &bytes) { return DigestBuilder().bytes(bytes).hex(); }

std::string sha256_of_floats(const float *values, std::size_t count) {
    return DigestBuilder().floats(values, count).hex();
}

std::string sha256_of_u32(const std::uint32_t *values, std::size_t count) {
    return DigestBuilder().u32(values, count).hex();
}

}
