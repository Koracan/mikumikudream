#pragma once

#include <atomic>
#include <condition_variable>
#include <cstddef>
#include <functional>
#include <mutex>
#include <thread>
#include <vector>

namespace mmdm {

//   The most threads one evaluator's per-model work may run on, the caller included.
constexpr int kMostModelThreads = 32;

//   $MMDM_MODEL_THREADS=<n>: how many threads the per-model work of one evaluator may run on, the caller
//   included. Absent, empty, "off", "0" and "1" are one thread: the caller alone, and not a thread is started.
//   Anything the number cannot say is one thread too (a knob that cannot be read is not a wide-open knob).
int model_threads_from_the_environment();

//   The three counter-proof arms of the per-model parallel path, each read once per process:
bool model_warnings_are_merged_by_finish();
bool model_skin_is_its_own_round();
bool model_worker_samples_the_previous_frame();
bool model_rounds_spawn_their_threads();

//   The threads one model's work runs on. They are started when this pool is built and they stay until it
//   goes away, so a beat pays for no thread. A round hands job(model) to them and returns when every job of
//   that round has run; the caller runs jobs too, so a scene of one model never pays for a handover.
class ModelWorkers {
  public:
    explicit ModelWorkers(int threads);
    ~ModelWorkers();
    ModelWorkers(const ModelWorkers &) = delete;
    ModelWorkers &operator=(const ModelWorkers &) = delete;

    //   The threads a round may run on, the caller included (1 = the caller alone).
    int threads() const { return threads_; }
    //   How many of them are threads of their own (0 when the caller alone does the work).
    int resident_threads() const { return static_cast<int>(helpers_.size()); }
    //   How many rounds were woken, how many per-model jobs those rounds ran, and how many threads this pool
    //   has started in all. The last one is what tells a resident pool from one that pays for its threads
    //   every round: a pool that starts a thread per round says so here.
    long long rounds() const { return rounds_; }
    long long jobs() const { return jobs_; }
    long long starts() const { return starts_; }

    //   One round: every job of this round has run when this returns. A round of one job runs on the caller.
    void run(std::size_t count, const std::function<void(std::size_t)> &job);

  private:
    void helper_loop();
    void run_on_the_resident_threads(std::size_t count, const std::function<void(std::size_t)> &job);
    void run_on_threads_of_this_round(std::size_t count, const std::function<void(std::size_t)> &job);

    int threads_ = 1;
    bool spawn_each_round_ = false;
    std::vector<std::thread> helpers_;
    std::mutex mutex_;
    std::condition_variable wake_;
    std::condition_variable finished_;
    const std::function<void(std::size_t)> *job_ = nullptr;
    std::size_t count_ = 0;
    std::atomic<std::size_t> next_{0};
    std::size_t running_ = 0;
    unsigned long long generation_ = 0;
    bool stopping_ = false;
    long long rounds_ = 0;
    long long jobs_ = 0;
    long long starts_ = 0;
};

}
