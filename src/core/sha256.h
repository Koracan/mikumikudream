#pragma once

#include <cstddef>
#include <cstdint>
#include <string>

namespace mmdm {

class Sha256 {
  public:
    Sha256();

    void update(const void *data, std::size_t size);

    //   The digest as the 32 bytes it is: a reader that wants bytes never goes through the text form, and the text
    //   form is written from these bytes.
    void digest(std::uint8_t *out);
    std::string hex_digest();

  private:
    void transform(const unsigned char *block);

    std::uint32_t h_[8];
    unsigned char buffer_[64];
    std::size_t buffered_;
    std::uint64_t total_bytes_;
};

}
