"""
summarise_runs.py -- the numbers for the report, from the run files and board_check.json.

    python summarise_runs.py

1. Evaluation: baseline vs final on day 1 and day 2 (board runs, scored like score_scene.py).
2. Cost breakdown of the final day-1 run: time per stage, runs per second, share of the processor.
3. Bytes in and out, and what raw sound would have cost.
4. Energy estimate from ESP32-S3 datasheet values (an estimate, not a measurement).
"""
import json

from score_scene import score

RUNS = {  # (day, which): run file
    (1, "baseline"): "run_17_baseline.json",
    (1, "final"): "run_17_final_hub127.json",
    (2, "baseline"): "run_17_day2_baseline_190633.json",
    (2, "final"): "run_17_day2_final.json",
}
TRUTH = {1: "scene_17_truth.json", 2: "scene_17_day2_truth.json"}

# ESP32-S3 Series Datasheet, Table "Current consumption in Modem-sleep mode" (radios off), 3.3 V, 25 C,
# CPU at 240 MHz: idle (WAITI) 32.9 mA; one core busy, 32-bit data access 51.2 mA;
# one core, 128-bit (SIMD) access 72.4 mA. Datasheet values, not measured on our board.
V = 3.3
P_IDLE = 0.0329 * V
P_ACTIVE = 0.0512 * V
P_ACTIVE_SIMD = 0.0724 * V


def load(path): return json.load(open(path, encoding="utf-8"))


def main():
    print("1. EVALUATION (board runs, all VALID)")
    print(f"{'day':>3} {'run':9s} {'act recall':>12} {'act prec':>9} {'missed':>6} {'extra':>5} {'false wakes/h':>13} "
          f"{'word R/P':>11} {'gesture R/P':>12} {'delay s':>7}")
    for (day, which), f in RUNS.items():
        r = load(f); assert r["valid"], f
        s = score(r, load(TRUTH[day])); a = s["actions"]
        print(f"{day:>3} {which:9s} {a['recall']:>5.2f} ({a['correct']}/{a['true']}) {a['precision']:>9.2f} {a['missed']:>6} "
              f"{a['false']:>5} {s['false_wakes_per_hour']:>13} {s['word']['recall']:.2f}/{s['word']['precision']:.2f} "
              f"{s['gesture']['recall']:>6.2f}/{s['gesture']['precision']:.2f} {a['latency_avg_s']:>7}")
        print(f"      missed {a['missed_list']}  extra {a['false_list']}")

    r = load(RUNS[(1, "final")]); m = r["summary"]; info = r["info"]
    wall = m["wall_ms"] / 1000
    st = {k: v for k, v in (kv.split("=") for kv in r["settings"].split()[1:])}
    word_rps, gest_rps = 50 / int(st["word_hop"]), 50 / int(st["gest_hop"])
    framing = m["busy_total_us"] - m["feat_total_us"] - m["word_total_us"] - m["gest_total_us"] - m["detect_total_us"] - m["send_total_us"]
    rows = [
        ("MFCC features (A2)", f"{50 * wall:.0f} frames", m["feat_total_us"], m["feat_avg_us"], "50"),
        ("Word model (A3)", f"{info['word_bytes']:,} B {info['word_place']}/{info['word_kernel']}", m["word_total_us"], m["word_avg_us"], f"{word_rps:g}"),
        ("Gesture model (A4)", f"{info['gesture_bytes']:,} B {info['gesture_place']}/{info['gesture_kernel']}", m["gest_total_us"], m["gest_avg_us"], f"{gest_rps:g}"),
        ("Detection + door rules", "", m["detect_total_us"], None, f"{word_rps + gest_rps:g}"),
        ("Sending results", "", m["send_total_us"], None, ""),
        ("Framing, CRC, buffers", "", framing, None, ""),
        ("TOTAL busy", "", m["busy_total_us"], None, ""),
    ]
    print(f"\n2. COST BREAKDOWN, final day-1 run ({wall:.0f} s of stream)")
    print(f"{'stage':24s} {'memory':26s} {'busy ms':>9} {'us/run':>8} {'runs/s':>7} {'CPU %':>6}")
    for name, mem, us, per, rps in rows:
        print(f"{name:24s} {mem:26s} {us / 1000:>9.1f} {per if per is not None else '':>8} {rps:>7} {100 * us / 1e6 / wall:>6.2f}")
    hub = r["hub_replies"]
    bat = [h["timings_ms"]["battery"] for h in hub]; rep = [h["timings_ms"]["reply"] for h in hub]; fb = [h["from_board_ms"] for h in hub]
    print(f"Battery model (A1, laptop): {sum(bat) / len(bat):.1f} ms per decision; reply: {sum(rep) / len(rep):.1f} ms per decision "
          f"({hub[0]['reply_source']}); decision -> reply {sum(fb) / len(fb):.0f} ms average, {max(fb):.0f} ms max; {len(hub)} decisions")

    print("\n3. BYTES")
    raw = 16000 * 2 * wall
    print(f"into the board: {m['bytes_in']:,} B   out of it: {m['bytes_out']:,} B   "
          f"raw 16 kHz 16-bit sound alone would be {raw:,.0f} B ({raw / m['bytes_out']:,.0f} x more)")

    print("\n4. ENERGY ESTIMATE (datasheet values, 240 MHz, radios off; the chip never sleeps while streaming)")
    busy = m["busy_total_us"] / 1e6; models = (m["word_total_us"] + m["gest_total_us"]) / 1e6
    e_idle = P_IDLE * wall
    e_stages = busy * (P_ACTIVE - P_IDLE)
    e_models_simd = models * (P_ACTIVE_SIMD - P_IDLE)
    print(f"P_idle {P_IDLE:.4f} W, P_active {P_ACTIVE:.4f} W (SIMD {P_ACTIVE_SIMD:.4f} W)")
    print(f"idle baseline {P_IDLE:.4f} W x {wall:.0f} s = {e_idle:.2f} J")
    for name, _, us, _, _ in rows[:-1]:
        print(f"   {name:24s} {us / 1e6:7.2f} s x {P_ACTIVE - P_IDLE:.4f} W = {us / 1e6 * (P_ACTIVE - P_IDLE):.3f} J")
    print(f"day total = {e_idle:.2f} + {e_stages:.2f} = {e_idle + e_stages:.2f} J; the two models: "
          f"{models * (P_ACTIVE - P_IDLE):.3f} J ({e_models_simd:.3f} J if SIMD draws the 128-bit figure)")


if __name__ == "__main__":
    main()
