# VelocityDM Benchmarks

## Methodology

`tests/benchmark.py` runs a local range-capable HTTP server (stdlib
`ThreadingHTTPServer`) with configurable **per-connection throttle** and
**fixed latency**, serving a deterministic payload whose SHA-256 is verified
after every scenario. It drives the real `DownloadEngine` through its public
API only. Peak throughput is sampled every 100 ms from downloaded-byte deltas
and `item.speed`; CPU is `resource.getrusage` (self + children) delta; peak
RSS is `ru_maxrss`. Reproduce with:

```bash
python tests/benchmark.py
```

Per-connection throttling models servers that cap each connection, which is
the situation where segmented downloading helps. Unthrottled localhost numbers
mostly measure loopback + disk, not internet performance. The server runs in
the same process, so CPU/RSS figures include server-side payload handling and
overstate the client's own footprint; treat them as relative, not absolute.

## Environment

Linux 7.0.0-58-generic (x86_64), Python 3.12.3, 4 CPUs. Localhost loopback, temp directory on local disk.

## Results

| Scenario | Size (MB) | Conn | Time (s) | Avg (MB/s) | Peak (MB/s) | CPU (s) | Peak RSS (MB) | OK |
|---|---:|---:|---:|---:|---:|---:|---:|---|
| Small file 1MB, 1 conn, unthrottled | 1 | 1 | 0.16 | 6.22 | 4.98 | 0.16 | 32 | yes |
| Large 16MB, 1 conn, 2MB/s/conn, 50ms latency | 16 | 1 | 8.31 | 1.92 | 2.49 | 0.38 | 90 | yes |
| Large 16MB, 4 conn, 2MB/s/conn, 50ms latency | 16 | 4 | 2.74 | 5.83 | 9.96 | 1.40 | 164 | yes |
| Large 16MB, 8 conn, 2MB/s/conn, 50ms latency | 16 | 8 | 2.36 | 6.79 | 19.92 | 2.50 | 315 | yes |
| Large 16MB, 8 conn, unthrottled | 16 | 8 | 1.72 | 9.31 | 25.57 | 2.54 | 343 | yes |
| Pause/resume recovery (8MB, 4 conn) | 8 | 4 | 3.23 | 2.48 | 0.00 | 1.39 | 351 | yes |
| 3 simultaneous x 4MB, 4 conn each, 2MB/s/conn | 12 | 4 | 3.24 | 3.71 | 14.81 | 4.52 | 382 | yes |

- Pause/resume recovery (8MB, 4 conn): paused at 4.0MB, recovery to first new byte: 0.46s

## Honest limitations — no IDM comparison

Internet Download Manager is Windows-only, is not installed in this
environment, and cannot be benchmarked here under identical conditions.
**No claim is made that VelocityDM is faster or slower than IDM.** These
numbers only characterize VelocityDM's own engine (segmentation scaling,
pause/resume recovery, resource use) on a local synthetic server. A valid
IDM comparison would require both products on the same Windows machine,
same network, same server, same files, repeated runs.
