# 実験7-A：SRの防御依存度（シーモ指定 2026-12-04）
# O1（Radarなし）・O3（Pulse2枚）を使い、共通ロックを 0/2/4/6/8秒 と段階的に変え、
# どこから勝てなくなるかを見る。あわせて S1 で O1 と O3 が一致した理由を起動内訳で確認する。
import importlib.util, sys

spec = importlib.util.spec_from_file_location("exp", "exp_shield_sim.py")
sim = importlib.util.module_from_spec(spec); sys.modules["exp"] = sim; spec.loader.exec_module(sim)
sim.run_sanity_tests()
CT, CD, S = sim.ChipType, sim.ConditionType, sim.SlotConfig

SR_O1 = sim.BuildConfig(name="SR(O1)", slots=(
    S(1, CT.SHIELD, CD.RECENT_HIT), S(2, CT.SHIELD, CD.ALWAYS), S(3, CT.PULSE, CD.ALWAYS)))
SR_O3 = sim.BuildConfig(name="SR(O3)", slots=(
    S(1, CT.SHIELD, CD.RECENT_HIT), S(2, CT.SHIELD, CD.ALWAYS),
    S(3, CT.PULSE, CD.ALWAYS), S(4, CT.PULSE, CD.ALWAYS)))
CAND_A = sim.BuildConfig(name="候補A", slots=(
    S(1, CT.PULSE, CD.ALWAYS), S(2, CT.RADAR, CD.NOT_CAPTURED),
    S(3, CT.ANALYZE, CD.CAPTURED_AND_ANALYZE_UNDER_100), S(4, CT.PULSE, CD.ALWAYS)))
CAND_D = sim.BuildConfig(name="候補D", slots=(
    S(1, CT.PULSE, CD.ALWAYS), S(2, CT.RADAR, CD.NOT_CAPTURED),
    S(3, CT.PULSE, CD.ALWAYS), S(4, CT.PULSE, CD.EN_GTE_40)))

def runs(s):
    return " ".join(f"S{rt.config.slot_no}{rt.config.chip_type.value}:{rt.run_count}" for rt in s.slots)

def en_skips(s):
    return sum(v for rt in s.slots for k, v in rt.skip_reasons.items() if "EN不足" in k)

for lock in (0.0, 2.0, 4.0, 6.0, 8.0):
    sim.EXP_SHIELD_LOCK = lock
    print("=" * 110)
    print(f"共通ロック {lock:.0f}秒" + ("（S1現行）" if lock == 0 else ""))
    for sr in (SR_O1, SR_O3):
        for opp in (CAND_D, CAND_A):
            r = sim.simulate_battle(sr, opp)
            me, op = r.state_a, r.state_b
            res = "引分" if r.winner == "DRAW" else ("勝" if r.winner == "A" else "敗")
            print(f"{sr.name} vs {opp.name}: {res} | {r.duration_sec:.0f}s | SR HP {me.hp:.0f} 敵HP {op.hp:.0f} | "
                  f"吸収 {me.shield_absorbed:.0f} 展開 {me.shield_deploys}回 パルス {me.pulse_fires}回 与ダメ {me.damage_dealt:.0f}")
            if lock == 0.0:
                print(f"    起動 [{runs(me)}] EN内訳 {me.en_by_chip} EN不足スキップ {en_skips(me)}回 EN残 {me.en:.0f}")
sim.EXP_SHIELD_LOCK = 0.0
