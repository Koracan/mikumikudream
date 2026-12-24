module;

#include <cstddef>
#include <cstdint>
#include <string>

export module mmdm.sha256;

export namespace mmdm {

//   Whether this CPU has the instructions the fast kernel needs. A reading, so a run can say which kernel it took.
bool sha256_acceleration_available();

class Sha256 {
  public:
    Sha256();

    //   The same digest with the acceleration left out. Every CPU without the instructions runs that kernel, so it
    //   stays a product path; this door is how it is still reachable on a CPU that has them.
    static Sha256 without_acceleration();

    void update(const void *data, std::size_t size);

    //   The digest as the 32 bytes it is: a reader that wants bytes never goes through the text form, and the text
    //   form is written from these bytes.
    void digest(std::uint8_t *out);
    std::string hex_digest();

  private:
    explicit Sha256(bool accelerated);

    void transform(const unsigned char *block);
    void transform_blocks(const unsigned char *blocks, std::size_t block_count);

    std::uint32_t h_[8];
    unsigned char buffer_[64];
    std::size_t buffered_;
    std::uint64_t total_bytes_;
    bool accelerated_;
};

}
