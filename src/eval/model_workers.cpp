module;

#include "core/env.h"
#include <cstdlib>
#include <cstring>
#include <atomic>
#include <condition_variable>
#include <cstddef>
#include <functional>
#include <mutex>
#include <thread>
#include <vector>

module mmdm.eval;

namespace mmdm {
namespace {

constexpr const char *kThreadsEnv = "MMDM_MODEL_THREADS";
int clamp_threads(long long value) {
    if (value < 1)
        return 1;
    if (value > kMostModelThreads)
        return kMostModelThreads;
    return static_cast<int>(value);
}

}

int model_threads_from_environment() {
    const char *text = mmdm::environment(kThreadsEnv);
    if (text == nullptr || *text == '\0' || std::strcmp(text, "off") == 0)
        return 1;
    char *end = nullptr;
    const long long value = std::strtoll(text, &end, 10);
    if (end == nullptr || *end != '\0')
        return 1;
    return clamp_threads(value);
}

ModelWorkers::ModelWorkers(int threads) : threads_(clamp_threads(threads)) {
    if (threads_ <= 1)
        return;
    helpers_.reserve(static_cast<std::size_t>(threads_ - 1));
    for (int at = 1; at < threads_; at++) {
        try {
            helpers_.emplace_back([this]() { helper_loop(); });
            starts_ += 1;
        } catch (...) {
            break;
        }
    }
}

ModelWorkers::~ModelWorkers() {
    {
        std::lock_guard<std::mutex> lock(mutex_);
        stopping_ = true;
        generation_ += 1;
    }
    wake_.notify_all();
    for (std::thread &helper : helpers_) {
        if (helper.joinable())
            helper.join();
    }
}

void ModelWorkers::run(std::size_t count, const std::function<void(std::size_t)> &job) {
    if (count == 0)
        return;
    rounds_ += 1;
    jobs_ += static_cast<long long>(count);
    if (count == 1) {
        job(0);
        return;
    }
    if (threads_ <= 1) {
        for (std::size_t index = 0; index < count; index++)
            job(index);
        return;
    }
    run_on_resident_threads(count, job);
}

void ModelWorkers::helper_loop() {
    unsigned long long seen = 0;
    for (;;) {
        const std::function<void(std::size_t)> *job = nullptr;
        std::size_t count = 0;
        {
            std::unique_lock<std::mutex> lock(mutex_);
            wake_.wait(lock, [this, seen]() { return stopping_ || generation_ != seen; });
            if (stopping_)
                return;
            seen = generation_;
            job = job_;
            count = count_;
        }
        try {
            for (;;) {
                const std::size_t index = next_.fetch_add(1);
                if (index >= count)
                    break;
                (*job)(index);
            }
        } catch (...) {
        }
        {
            std::lock_guard<std::mutex> lock(mutex_);
            running_ -= 1;
            if (running_ == 0)
                finished_.notify_one();
        }
    }
}

void ModelWorkers::run_on_resident_threads(std::size_t count, const std::function<void(std::size_t)> &job) {
    {
        std::lock_guard<std::mutex> lock(mutex_);
        job_ = &job;
        count_ = count;
        next_.store(0);
        running_ = helpers_.size();
        generation_ += 1;
    }
    wake_.notify_all();
    try {
        for (;;) {
            const std::size_t index = next_.fetch_add(1);
            if (index >= count)
                break;
            job(index);
        }
    } catch (...) {
        //   The helpers read the job through job_ until they are all done: this round has to wait for them
        //   before the caller unwinds, or they would run a job that is gone.
        std::unique_lock<std::mutex> lock(mutex_);
        finished_.wait(lock, [this]() { return running_ == 0; });
        job_ = nullptr;
        throw;
    }
    std::unique_lock<std::mutex> lock(mutex_);
    finished_.wait(lock, [this]() { return running_ == 0; });
    job_ = nullptr;
}

}
