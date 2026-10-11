// 内容摘要的**一处**接口：四种切法 —— 文本 / 字节 / float 序列 / u32 序列。
//
// 为什么只有这一处：这四种切法从前在七个文件里各写一份逐字同形的包装（都是"建一个 Sha256、喂一段
// 字节、取回那 64 位"），于是"喂进去的到底是哪几个字节"每处都要重新读一遍、重新决定一次。
// 哈希算法仍然只有 report/sha256.cpp 那一份实现；这里只把"喂什么"写一次。
//
// 四种切法都是**原样**喂：文本与字节就是它们自己那几个字节，float / u32 序列是 count * sizeof(T)
// 个本机字节序的字节；不换算、不加长度前缀、不排序。所以同一样东西在这里得到同一个值 —— 换落点
// 不得改值，这就是这一处可被守住的性质。
#pragma once

#include "report/sha256.h"

#include <cstddef>
#include <cstdint>
#include <string>
#include <vector>

namespace mmdm {

//   一份摘要：切法只决定喂什么，喂进去的顺序 = 调用顺序。几段字节合成一份摘要时，往同一个对象上
//   按顺序接着喂即可 —— sha256 按字节累积，所以它与"一次喂完"逐位同值。
class DigestBuilder {
public:
    DigestBuilder &text(const std::string &text);
    DigestBuilder &bytes(const std::vector<std::uint8_t> &bytes);
    DigestBuilder &floats(const float *values, std::size_t count);
    DigestBuilder &u32(const std::uint32_t *values, std::size_t count);

    //   取回小写十六进制的 64 位。一份摘要只取一次（与 Sha256 同一条纪律）。
    std::string hex();

private:
    Sha256 hash_;
};

//   最常用的一步：一样东西、一份摘要（四种切法各一个）。空的那一份照样有一个值（空输入的摘要），
//   不是"没有摘要"。
std::string sha256_of_text(const std::string &text);
std::string sha256_of_bytes(const std::vector<std::uint8_t> &bytes);
std::string sha256_of_floats(const float *values, std::size_t count);
std::string sha256_of_u32(const std::uint32_t *values, std::size_t count);

}  // namespace mmdm
