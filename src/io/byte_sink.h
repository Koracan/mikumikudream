// 写侧的最小字节汇。PMX/VMD 的全部输出都从这里出去。
//
// 票 02 的确定性要求（票 08 的前提）：同一输入 → 逐位相同的字节流。
// 因此这里只写显式字节：不 dump 结构体内存、不依赖对齐/padding、不写未初始化内存、
// 不写时间戳或随机数。所有定长字段的多余字节都由 zeros() 显式清零。
#pragma once

#include <cstddef>
#include <cstdint>
#include <cstring>
#include <string>
#include <vector>

namespace mmdm {
namespace io {

class ByteSink {
public:
    void u8(std::uint8_t v) { buf_.push_back(v); }
    void i8(std::int8_t v) { buf_.push_back(static_cast<std::uint8_t>(v)); }

    void u16(std::uint16_t v) {
        u8(static_cast<std::uint8_t>(v & 0xffu));
        u8(static_cast<std::uint8_t>((v >> 8) & 0xffu));
    }
    void i16(std::int16_t v) { u16(static_cast<std::uint16_t>(v)); }

    void u32(std::uint32_t v) {
        for (int i = 0; i < 4; ++i) u8(static_cast<std::uint8_t>((v >> (8 * i)) & 0xffu));
    }
    void i32(std::int32_t v) { u32(static_cast<std::uint32_t>(v)); }

    void f32(float v) {
        std::uint32_t bits = 0;
        std::memcpy(&bits, &v, sizeof(bits));  // 按位取，不经过 double 转换
        u32(bits);
    }

    void bytes(const void* p, std::size_t n) {
        const std::uint8_t* q = static_cast<const std::uint8_t*>(p);
        buf_.insert(buf_.end(), q, q + n);
    }
    void bytes(const std::string& s) { bytes(s.data(), s.size()); }
    void zeros(std::size_t n) { buf_.insert(buf_.end(), n, static_cast<std::uint8_t>(0)); }

    void vec3(const float* v) { f32(v[0]); f32(v[1]); f32(v[2]); }
    void vec4(const float* v) { f32(v[0]); f32(v[1]); f32(v[2]); f32(v[3]); }

    // 变宽索引（PMX）：index < 0 写成全 1（PMX 里 -1 就是全 1），否则 size 字节小端。
    // 返回 false 表示越界 —— 调用方报错，绝不静默截断。
    bool index(std::int32_t index, int size) {
        if (size != 1 && size != 2 && size != 4) return false;
        if (index < 0) {
            const std::size_t base = buf_.size();
            zeros(static_cast<std::size_t>(size));
            for (int i = 0; i < size; ++i) buf_[base + static_cast<std::size_t>(i)] = 0xff;
            return true;
        }
        if (size == 1 && index > 0xff) return false;
        if (size == 2 && index > 0xffff) return false;
        if (size == 1) {
            u8(static_cast<std::uint8_t>(index));
        } else if (size == 2) {
            u16(static_cast<std::uint16_t>(index));
        } else {
            i32(index);
        }
        return true;
    }

    const std::vector<std::uint8_t>& data() const { return buf_; }
    std::size_t size() const { return buf_.size(); }
    void clear() { buf_.clear(); }

private:
    std::vector<std::uint8_t> buf_;
};

}  // namespace io
}  // namespace mmdm
