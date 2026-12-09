# The Complete Smart Doorbell — Team 17 (Students on Chips)

AI255TBD Edge AI · Course Project (Assignments 3 + 4) · ESP32-S3-DevKitC-1 N16R8

The kit's original instructions are in [KIT_README.md](KIT_README.md) and the brief in `Edge_AI_Course_Project_Brief.pdf`.

## Final system

| Part | Choice |
|---|---|
| Word model | QAT, 8-bit (637 → 64 → 32 → 6), test accuracy 0.833 (float 0.819) |
| Gesture model | QAT, 8-bit (600 → 64 → 32 → 6), test accuracy 0.917 (float 0.875) |
| Placement / kernel | both models in SRAM, ESP-NN SIMD kernel (word 822 µs, gesture 740 µs per run) |
| Detection settings | word_hop 10, word_thr 0.80, word_need 2, word_cool 1.0, gest_hop 10, gest_thr 0.80, gest_need 2, gest_cool 4.0, awake 6.0 |
| Door logic change | per-class gesture cool-down (4 s), 1 s pause after any detection, a knock may fire on one run at p ≥ 0.99 (`doorbell_system/door_logic.h`, mirrored in `doorbell_twin.py`) |
| Hub | own Assignment 1 battery model on port 8001; template replies with checks (`hub/reply.py`) |

## Results (board, all runs VALID)

| Day | Run | Action recall | Precision | False wake-ups / h | File |
|---|---|---|---|---|---|
| 1 | baseline | 0.87 (33/38) | 0.94 | 12 | `run_17_baseline.json` |
| 1 | final | 1.00 (38/38) | 0.97 | 12 | `run_17_final_hub127.json` |
| 2 | baseline | 0.97 (33/34) | 0.97 | 12 | `run_17_day2_baseline_190633.json` |
| 2 | final | 0.97 (33/34) | 0.94 | 24 | `run_17_day2_final.json` |
| 5 | rehearsal (unseen) | 0.95 (37/39) | 0.97 | 12 | `run_17_day5_rehearsal.json` |

Settings and logic were tuned on day 1 only, then frozen. `python summarise_runs.py` prints the evaluation, the cost breakdown, bytes and the energy estimate.

Other run files: `run_17_final.json` (final day 1 with `--hub http://localhost:8000`, same detections, slower hub link on Windows), `run_17_demo_defaults.json` (shipped demo models, 60 s), `run_17_demo_172836.json` (demo models at 0.3 thresholds, link test). **Invalid runs, kept for honesty, not used:** `run_17_demo.json`, `run_17_demo_171825.json`, `run_17_day2_baseline.json` (see setup notes).

## Setup used (differences from the tested kit)

- Python 3.12.10, the exact pinned packages from `requirements.txt` (pip run as `python -m pip`).
- Arduino core **esp32 3.3.3** (4.0.0 was installed first: it has no ESP-NN, `espnn=no`).
- Board options: ESP32S3 Dev Module, USB CDC On Boot: Enabled, PSRAM: OPI, **USB Mode: USB-OTG (TinyUSB)**. With the default "Hardware CDC and JTAG" mode, Windows held back any board reply that was a multiple of 64 bytes (the 128-byte `SETTINGS` line) until the next write, so commands got each other's answers and runs failed. Board on **COM7**; uploads go through the CH343 port (**COM5**).
- `play_scene.py`: the laptop's reader waited 30 s for a board message before calling the run invalid; day 2 has a 36.7 s stretch with no events, so a correctly silent doorbell failed. Raised to 120 s (a missing end-of-run summary still marks a real failure).
- Hub reached as `http://127.0.0.1:8000`: on Windows `localhost` first tries IPv6 and added about 2 s to new connections.

## Run it

```
python -m venv .venv && .venv\Scripts\activate && python -m pip install -r requirements.txt
python door_scene.py --team 17 --day N
# terminal 2, in the Assignment 1 repo:  python -m uvicorn app.main:app --port 8001
# terminal 3, here:                      python -m uvicorn hub.app:app --port 8000
python board_link.py --port COM7 send "PLACE word sram"     # after every reset: also PLACE gesture sram,
python board_link.py --port COM7 send "KERNEL word simd"    # KERNEL gesture simd
python play_scene.py --team 17 --port COM7 --day N --hub http://127.0.0.1:8000 --tag demo
```
