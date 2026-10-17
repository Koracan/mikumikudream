import subprocess, time, collections

def churn(n):
    order = []
    t0 = time.time()
    for i in range(n):
        p = subprocess.Popen(["cmd", "/c", "exit"], stdin=subprocess.DEVNULL,
                             stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        order.append(p.pid)
        p.wait()
        if i and i % 200 == 0:
            print("  ... %d spawns in %.1fs" % (i, time.time() - t0), flush=True)
    print("  %d spawns in %.1fs" % (n, time.time() - t0), flush=True)
    return order

order = churn(400)
seen = collections.Counter(order)
reused = [(pid, c) for pid, c in seen.items() if c > 1]
print("spawns=%d distinct=%d reused-numbers=%d" % (len(order), len(seen), len(reused)))
pos = {}
first = None
for i, pid in enumerate(order):
    if pid in pos:
        first = (i, pid, pos[pid])
        break
    pos[pid] = i
print("first reuse:", first)
print("pid range: %d..%d" % (min(order), max(order)))
