# 実験5：シールド展開ルールの構造比較 S1〜S5（シーモ指定 2026-12-04）
# チップ数値・HP・戦闘時間・タイムアップ判定は変更しない。変更するのはシールドの展開ルールだけ。
import importlib.util, sys

spec = importlib.util.spec_from_file_location("exp", "exp_shield_sim.py")
sim = importlib.util.module_from_spec(spec); sys.modules["exp"] = sim; spec.loader.exec_module(sim)
sim.run_sanity_tests()
CT, CD, S = sim.ChipType, sim.ConditionType, sim.SlotConfig

SR = sim.BuildConfig(name="SHIELD_ROTATION", slots=(
    S(1, CT.SHIELD, CD.RECENT_HIT), S(2, CT.SHIELD, CD.ALWAYS),
    S(3, CT.RADAR, CD.NOT_CAPTURED), S(4, CT.PULSE, CD.ALWAYS)))
CAND_A = sim.BuildConfig(name="候補A", slots=(
    S(1, CT.PULSE, CD.ALWAYS), S(2, CT.RADAR, CD.NOT_CAPTURED),
    S(3, CT.ANALYZE, CD.CAPTURED_AND_ANALYZE_UNDER_100), S(4, CT.PULSE, CD.ALWAYS)))
CAND_D = sim.BuildConfig(name="候補D", slots=(
    S(1, CT.PULSE, CD.ALWAYS), S(2, CT.RADAR, CD.NOT_CAPTURED),
    S(3, CT.PULSE, CD.ALWAYS), S(4, CT.PULSE, CD.EN_GTE_40)))
BUILDS = [SR, CAND_A, CAND_D]

CONDITIONS = [
    ("S1 現行ルール", {}),
    ("S2 同種CD共有（シールド）", {"EXP_SHARED_SHIELD_CD": True}),
    ("S3 共通ロック4秒", {"EXP_SHIELD_LOCK": 4.0}),
    ("S4 共通ロック8秒", {"EXP_SHIELD_LOCK": 8.0}),
    ("S5 シールド最大1枚", {"EXP_SHIELD_MAX1": True}),
]

def side_line(tag, s, opp):
    return (f"{tag}: HP {s.hp:5.0f} 与ダメ {s.damage_dealt:5.0f} 吸収 {s.shield_absorbed:4.0f} 展開 {s.shield_deploys}回 "
            f"非展開 {s.shield_gap:4.1f}s パルス {s.pulse_fires}回 盾なし時通過 {s.pulses_through}回 "
            f"解析 {s.analyze_reached}/{s.analyze_consumed} EN {s.en_by_chip}")

for label, flags in CONDITIONS:
    for k, v in flags.items():
        setattr(sim, k, v)
    print("=" * 110)
    print(label)
    tally = {b.name: [0, 0, 0] for b in BUILDS}
    for a in BUILDS:
        for b in BUILDS:
            if a is b:
                continue
            r = sim.simulate_battle(a, b)
            if r.winner == "DRAW":
                tally[a.name][2] += 1; tally[b.name][2] += 1; res = "引分"
            elif r.winner == "A":
                tally[a.name][0] += 1; tally[b.name][1] += 1; res = f"{a.name}勝"
            else:
                tally[b.name][0] += 1; tally[a.name][1] += 1; res = f"{b.name}勝"
            print(f"[{a.name} vs {b.name}] {res} | {r.duration_sec:.0f}s")
            print("   " + side_line("A:" + a.name, r.state_a, r.state_b))
            print("   " + side_line("B:" + b.name, r.state_b, r.state_a))
    print("  集計:", {k: f"{v[0]}勝{v[1]}敗{v[2]}分" for k, v in tally.items()})
    for k in flags:
        setattr(sim, k, False if isinstance(flags[k], bool) else 0.0)
