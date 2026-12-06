# -*- coding: utf-8 -*-
"""
優先1 Step 1：基本動作確認（1-A、NORMAL×16、スキャン間隔0.5s、6パターン）

出力：
- step1_summary.csv（6パターンの集計）
- step1_log_<label>.csv（パターンごとのイベントログ）
"""

import csv
import io

from priority1_16slot_proto import Config, run, summary_row, log_to_csv

PATTERNS = [("A", "P1"), ("A", "P3"), ("B", "P1"), ("B", "P3"), ("C", "P1"), ("C", "P3")]

rows = []
for act, ptr in PATTERNS:
    cfg = Config(en_mode="UNLIMITED", activation=act, pointer=ptr,
                 scan_interval_ticks=5, board=("NORMAL",) * 16)
    res = run(cfg)
    rows.append(summary_row(res))
    with io.open("step1_log_%s.csv" % cfg.label(), "w", encoding="utf-8", newline="") as f:
        f.write(log_to_csv(res))
    print("done", cfg.label())

with io.open("step1_summary.csv", "w", encoding="utf-8", newline="") as f:
    w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
    w.writeheader()
    for r in rows:
        w.writerow(r)
print("wrote step1_summary.csv")
