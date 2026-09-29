// 流式 SHA-256（票 08 拥有 src/report/）。
//
// 为什么自己实现：manifest 的每个输入/输出都要记 sha256，而**大文件不能整个读进内存**
// （那份第三方模型见证 的 VMD （体积数字按政策移除），ABC 会更大），所以这里只给流式接口，调用方按 （体积数字按政策移除） 块喂。
//
// 为什么不用系统库（BCrypt/CryptoAPI）：本模块只想依赖标准库，不给构建加平台链接依赖；
// 正确性由 tests/test_08_manifest.py 用 Python hashlib 对**多种长度**（0 / 55 / 56 / 64 / 1000000+
// 以及真实资产）的独立对账来钉，长度特意覆盖 SHA-256 的分块与填充边界。
//
// 规范：FIPS 180-4。输出一律 64 位**小写**十六进制（plan §6.1 硬要求 2）。
#pragma once

#include <cstddef>
#include <cstdint>
#include <string>

namespace mmdm {

class Sha256 {
public:
    Sha256();

    void update(const void* data, std::size_t size);

    // 结束并返回小写十六进制摘要。只能调用一次（之后再 update 是未定义行为）。
    std::string hex_digest();

private:
    void transform(const unsigned char* block);

    std::uint32_t h_[8];
    unsigned char buffer_[64];
    std::size_t buffered_;
    std::uint64_t total_bytes_;
};

}  // namespace mmdm
