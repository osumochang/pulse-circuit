# -*- coding: utf-8 -*-
"""
優先1 Step 2：起動方式×ポインタ方式の本格比較（1-A、NORMAL×16、スキャン間隔0.5s、6パターン）

Step 1 と同じ構成を、比較分析用に集計し直す（決定論のため数値は Step 1 と一致する）。
偏り指標（スロット別起動の最大/最小・ゼロ起動スロット数・上位6スロットのシェア）と
latency の中央値を追加する。

出力：step2_summary.csv
"""

import csv
import io
import statistics

from priority1_16slot_proto import Config, run, summary_row

PATTERNS = [("A", "P1"), ("A", "P3"), ("B", "P1"), ("B", "P3"), ("C", "P1"), ("C", "P3")]

rows = []
for act, ptr in PATTERNS:
    cfg = Config(en_mode="UNLIMITED", activation=act, pointer=ptr,
                 scan_interval_ticks=5, board=("NORMAL",) * 16)
    res = run(cfg)
    row = summary_row(res)
    acts = res.activations_per_slot
    row["act_min"] = min(acts)
    row["act_max"] = max(acts)
    row["act_zero_slots"] = sum(1 for x in acts if x == 0)
    row["act_top6_share"] = "%.3f" % (sum(sorted(acts, reverse=True)[:6]) / sum(acts))
    row["latency_median_s"] = ("%.2f" % (statistics.median(res.latencies) / 10.0)
                               if res.latencies else "")
    rows.append(row)
    print("done", cfg.label())

with io.open("step2_summary.csv", "w", encoding="utf-8", newline="") as f:
    w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
    w.writeheader()
    for r in rows:
        w.writerow(r)
print("wrote step2_summary.csv")
