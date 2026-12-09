// door_logic.h -- how the doorbell turns model outputs into decisions. THIS IS THE FILE TO IMPROVE.
//
// Two steps:
//   1. Detector: the models run on sliding windows many times a second. A Detector decides when a
//      run of outputs really is a word or a gesture: sure enough (thr), several runs in a row agree
//      (need), and not too soon after the last one (cool).
//   2. Door: the rules of the door. A wave or knock wakes it ("visitor"); within `awake` seconds
//      one command is taken; tilt is the owner's do-not-disturb; everything else is ignored.
//
// All the numbers live in Settings and can be changed without re-uploading:  SET word_thr=0.9
// doorbell_twin.py runs exactly this logic on your laptop, so you can try settings in seconds.
#pragma once
#include <string.h>

struct Settings {
  int   word_hop = 10;      // run the word model every N feature frames (1 frame = 20 ms)
  float word_thr = 0.80f;   // how sure (softmax probability)
  int   word_need = 2;      // this many runs in a row must agree
  float word_cool = 1.0f;   // seconds to ignore words after one is found
  int   gest_hop = 10;      // run the gesture model every N motion samples (1 sample = 20 ms)
  float gest_thr = 0.80f;
  int   gest_need = 2;
  float gest_cool = 4.0f;   // per class: a gesture only blocks a repeat of ITSELF for this long
  float awake = 6.0f;       // seconds the door stays awake after a visitor
};
static Settings S;

// SET name=value. Returns false if the name is unknown.
static bool settingsSet(const char *name, const char *val) {
  float v = atof(val);
  if (!strcmp(name, "word_hop")) S.word_hop = v < 1 ? 1 : (int)v;
  else if (!strcmp(name, "word_thr")) S.word_thr = v;
  else if (!strcmp(name, "word_need")) S.word_need = v < 1 ? 1 : (int)v;
  else if (!strcmp(name, "word_cool")) S.word_cool = v;
  else if (!strcmp(name, "gest_hop")) S.gest_hop = v < 1 ? 1 : (int)v;
  else if (!strcmp(name, "gest_thr")) S.gest_thr = v;
  else if (!strcmp(name, "gest_need")) S.gest_need = v < 1 ? 1 : (int)v;
  else if (!strcmp(name, "gest_cool")) S.gest_cool = v;
  else if (!strcmp(name, "awake")) S.awake = v;
  else return false;
  return true;
}

// Gesture-only rules (Team 17), chosen on day 1 from the scorer's mistake lists:
//  - a long circle/tilt used to fire twice when the shared cool-down ran out -> cool-down per class
//  - one early false gesture used to block a real, different one for gest_cool s -> only a short
//    pause after ANY gesture (ANY_COOL), the long cool-down applies to the same class only
//  - knocks are short spikes that rarely give `need` sure runs in a row -> one run at
//    p >= KNOCK_ONE_THR is enough for a knock
static const float ANY_COOL = 1.0f;        // s, after any detection (never longer than `cool`)
static const int   KNOCK = 4;              // gesture class index of knock
static const float KNOCK_ONE_THR = 0.99f;

struct Detector {
  int ignoreA = -1, ignoreB = -1;    // classes that are never an event (_unknown/_silence, or idle)
  int last = -1, run = 0;
  float lastFire = -1e9f;            // last detection of any class
  float lastFireOf[16];              // last detection of each class
  Detector() { for (int i = 0; i < 16; i++) lastFireOf[i] = -1e9f; }
  bool isGesture() const { return ignoreA == 0; }   // the gesture detector ignores class 0 (idle)
  // returns the class if this run of the model completes a detection, else -1
  int step(float t, const float *p, int n, float thr, int need, float cool) {
    int k = 0;
    for (int i = 1; i < n; i++) if (p[i] > p[k]) k = i;
    if (k == ignoreA || k == ignoreB || p[k] < thr) { last = -1; run = 0; return -1; }
    run = (k == last) ? run + 1 : 1;
    last = k;
    bool sure = run >= need || (isGesture() && k == KNOCK && p[k] >= KNOCK_ONE_THR);
    float anyCool = cool < ANY_COOL ? cool : ANY_COOL;      // words: cool 1 s -> same as before
    if (sure && t - lastFireOf[k] >= cool - 1e-3f && t - lastFire >= anyCool - 1e-3f) {   // 1 ms tolerance: float rounding
      lastFire = t; lastFireOf[k] = t; run = 0; return k;
    }
    return -1;
  }
};

// actions, in the order the laptop knows them
enum Action { A_NONE = -1, A_VISITOR = 0, A_RING, A_MESSAGE, A_CANCEL, A_URGENT, A_DND };
static const char *ACTION_NAMES[] = {"visitor", "ring", "message", "cancel", "urgent", "dnd"};

// word classes:    0 on, 1 off, 2 stop, 3 go, 4 _unknown, 5 _silence
// gesture classes: 0 idle, 1 wave, 2 circle, 3 shake, 4 knock, 5 tilt
struct Door {
  float awakeUntil = -1.0f;
  int onWord(float t, int w) {
    if (t > awakeUntil + 1e-3f) return A_NONE;            // asleep: a passer-by, ignore
    int a = (w == 3) ? A_RING : (w == 0) ? A_MESSAGE : (w == 1 || w == 2) ? A_CANCEL : A_NONE;
    if (a != A_NONE) awakeUntil = -1.0f;                  // one command, then sleep
    return a;
  }
  int onGesture(float t, int g) {
    if (g == 1 || g == 4) { awakeUntil = t + S.awake; return A_VISITOR; }   // wave, knock
    if (g == 5) return A_DND;                                                // tilt
    if (t > awakeUntil + 1e-3f) return A_NONE;
    int a = (g == 2) ? A_MESSAGE : (g == 3) ? A_URGENT : A_NONE;
    if (a != A_NONE) awakeUntil = -1.0f;
    return a;
  }
};
