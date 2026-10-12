// 规范：FIPS 180-4。输出一律 64 位**小写**十六进制。
//
// 为什么是"分块喂"这个接口：要哈希的字节里有大文件（整份读进内存是不许的），所以这里只有
// update(data, size) 这一种收法，长度特意覆盖 SHA-256 的分块与填充边界；谁把一份摘要分几次喂、
// 谁一次喂完，值都逐位相同。
//
// 为什么住在这里（src/core/）：从字节算那 64 位是一个**纯函数** —— 不依赖场景、不依赖会话、
// 也不依赖任何上下文；它是全仓**唯一**一份实现（被记账字节那一族、点名要摘要那一族、验收器械
// 都吃它），而 core 是每个目标都已经链的那个最底下的公共叶子。
//
// 换一份实现（SHA-NI、系统实现、另一个库）要改的就是**这一个文件**：换掉 Sha256 的
// update / hex_digest 的算法，调用方一个字节都不用动。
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
