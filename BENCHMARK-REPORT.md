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
| Small file 1MB, 1 conn, unthrottled | 1 | 1 | 0.16 | 6.21 | 4.96 | 0.16 | 32 | yes |
| Large 16MB, 1 conn, 2MB/s/conn, 50ms latency | 16 | 1 | 8.32 | 1.92 | 2.49 | 0.36 | 90 | yes |
| Large 16MB, 4 conn, 2MB/s/conn, 50ms latency | 16 | 4 | 2.72 | 5.87 | 9.96 | 1.37 | 162 | yes |
| Large 16MB, 8 conn, 2MB/s/conn, 50ms latency | 16 | 8 | 1.96 | 8.16 | 26.43 | 1.99 | 312 | yes |
| Large 16MB, 8 conn, unthrottled | 16 | 8 | 1.77 | 9.03 | 38.44 | 2.44 | 316 | yes |
| Pause/resume recovery (8MB, 4 conn) | 8 | 4 | 3.21 | 2.50 | 0.00 | 1.19 | 332 | yes |
| 3 simultaneous x 4MB, 4 conn each, 2MB/s/conn | 12 | 4 | 2.65 | 4.53 | 16.17 | 3.45 | 371 | yes |

- Pause/resume recovery (8MB, 4 conn): paused at 4.0MB, recovery to first new byte: 0.43s

## Honest limitations — no IDM comparison

Internet Download Manager is Windows-only, is not installed in this
environment, and cannot be benchmarked here under identical conditions.
**No claim is made that VelocityDM is faster or slower than IDM.** These
numbers only characterize VelocityDM's own engine (segmentation scaling,
pause/resume recovery, resource use) on a local synthetic server. A valid
IDM comparison would require both products on the same Windows machine,
same network, same server, same files, repeated runs.
