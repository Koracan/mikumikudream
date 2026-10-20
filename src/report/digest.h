#pragma once

#include "core/sha256.h"

#include <cstddef>
#include <cstdint>
#include <string>
#include <vector>

namespace mmdm {

class DigestBuilder {
  public:
    DigestBuilder &text(const std::string &text);
    DigestBuilder &bytes(const std::vector<std::uint8_t> &bytes);
    DigestBuilder &floats(const float *values, std::size_t count);
    DigestBuilder &u32(const std::uint32_t *values, std::size_t count);

    std::string hex();

  private:
    Sha256 hash_;
};

std::string sha256_of_text(const std::string &text);
std::string sha256_of_bytes(const std::vector<std::uint8_t> &bytes);
std::string sha256_of_floats(const float *values, std::size_t count);
std::string sha256_of_u32(const std::uint32_t *values, std::size_t count);

}
