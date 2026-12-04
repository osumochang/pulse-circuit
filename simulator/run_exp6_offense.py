# 実験6：SRの攻撃効率の分解 O0〜O3（シーモ＋Gemini方針、スモーさん整理 2026-12-04）
# 条件：S3共通ロック4秒の下で実施。チップ数値・HP・時間・判定は変更しない。
# O0: 基準SR / O1: Radarを外す（空きスロットのまま＝3スロット構成、順序は維持）
# O2: Pulseの条件を「敵を捕捉中」に変更 / O3: Radarを2枚目のPulseに変更
import importlib.util, sys

spec = importlib.util.spec_from_file_location("exp", "exp_shield_sim.py")
sim = importlib.util.module_from_spec(spec); sys.modules["exp"] = sim; spec.loader.exec_module(sim)
sim.run_sanity_tests()
sim.EXP_SHIELD_LOCK = 4.0
CT, CD, S = sim.ChipType, sim.ConditionType, sim.SlotConfig

SR_BASE = sim.BuildConfig(name="SR(O0)", slots=(
    S(1, CT.SHIELD, CD.RECENT_HIT), S(2, CT.SHIELD, CD.ALWAYS),
    S(3, CT.RADAR, CD.NOT_CAPTURED), S(4, CT.PULSE, CD.ALWAYS)))
SR_O1 = sim.BuildConfig(name="SR(O1)", slots=(
    S(1, CT.SHIELD, CD.RECENT_HIT), S(2, CT.SHIELD, CD.ALWAYS),
    S(3, CT.PULSE, CD.ALWAYS)))
SR_O2 = sim.BuildConfig(name="SR(O2)", slots=(
    S(1, CT.SHIELD, CD.RECENT_HIT), S(2, CT.SHIELD, CD.ALWAYS),
    S(3, CT.RADAR, CD.NOT_CAPTURED), S(4, CT.PULSE, CD.CAPTURED)))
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

for sr in (SR_BASE, SR_O1, SR_O2, SR_O3):
    print("=" * 110)
    print(sr.name)
    for opp in (CAND_D, CAND_A):
        for first, second in ((sr, opp), (opp, sr)):
            r = sim.simulate_battle(first, second)
            mine = "A" if first is sr else "B"
            me = r.state_a if mine == "A" else r.state_b
            op = r.state_b if mine == "A" else r.state_a
            res = "引分" if r.winner == "DRAW" else ("勝" if r.winner == mine else "敗")
            print(f"vs {opp.name}（{mine}側）: {res} | {r.duration_sec:.0f}s | SR HP {me.hp:.0f} 敵HP {op.hp:.0f} | "
                  f"SR与ダメ {me.damage_dealt:.0f} 吸収 {me.shield_absorbed:.0f} 展開 {me.shield_deploys}回 パルス {me.pulse_fires}回")
            print(f"    SR起動内訳 [{runs(me)}] EN内訳 {me.en_by_chip} EN残 {me.en:.0f}")
            print(f"    敵与ダメ {op.damage_dealt:.0f} パルス {op.pulse_fires}回 解析 {op.analyze_reached}/{op.analyze_consumed} EN内訳 {op.en_by_chip}")
