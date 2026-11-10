#pragma once

#include <string>

namespace mmdm {

struct DigestSources {
    virtual ~DigestSources() = default;
    virtual int current_frame() const = 0;
    virtual int start_frame() const = 0;
    virtual std::string preview() const = 0;
    virtual bool edit_data(std::string *hex, std::string *problem) = 0;
    virtual bool viewport_batch(std::string *hex, std::string *problem) = 0;
    virtual bool one_frame(int frame, std::string *hex, std::string *problem) = 0;
};

}
