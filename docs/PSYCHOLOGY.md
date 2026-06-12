# Sentinel vs. the evidence: how the design maps to addiction psychology

This document audits the original Sentinel concept against established
findings in addiction prevention and rehabilitation, and explains every place
v2 deliberately deviates from the original prompt. Short version: **the core
intuition is remarkably well-aligned with the research; v2 changes the parts
where the original framing would have worked against the user.**

---

## Where the original plan matches conventional wisdom

### 1. "Relapse is a process, not an event" — the trajectory premise
The single best idea in the prompt. Marlatt & Gordon's **Relapse Prevention
model** — still the backbone of CBT-based addiction treatment — describes
relapse as a *chain*: seemingly irrelevant decisions → high-risk situation →
urge → lapse. Intervening early in the chain is far cheaper than fighting the
urge at its peak. Sentinel's trajectory engine (momentum/acceleration over
time windows, never isolated events) is a faithful computational translation
of that model.

### 2. Self-monitoring as intervention
Decades of **ecological momentary assessment (EMA)** work show a reactivity
effect: merely observing a behavior reduces it. A system whose primary job is
to *restore awareness* is on solid ground before it ever intervenes.

### 3. Agency preservation over coercion
**Self-Determination Theory** (Deci & Ryan): autonomy-supportive interventions
outperform controlling ones on every long-term outcome. **Motivational
Interviewing** (Miller & Rollnick) was built on the observation that
confrontation produces resistance, while reflective listening produces change
talk. **Psychological reactance** (Brehm): people defy what threatens their
freedom — blockers get uninstalled at exactly the moment they're needed most.
The prompt's "companion, not warden" stance is the evidence-based stance.

### 4. Personalized triggers, not generic morality
The strongest predictor of an individual's lapses is that individual's
history. Functional analysis in CBT does exactly what Sentinel's trigger
learning does: build a personal map of antecedent → behavior → consequence.
Generic "bad site" lists are the opposite of this.

### 5. Post-relapse replay
This is **behavioral chain analysis** (a core DBT technique) by another name.
Reconstructing the chain with timestamps, then asking the user to mark
turning points, is precisely how clinicians teach pattern recognition.

### 6. Late-night vulnerability, fatigue, deterministic core
Ego-depletion debates aside, time-of-day and sleep-pressure effects on
self-regulation are robust. And keeping the LLM out of the safety-critical
loop mirrors clinical practice: protocols are deterministic; the therapeutic
*relationship* is where warmth lives.

---

## Where v2 deviates from the prompt, and the evidence behind each change

### 1. "Confessions" → reflections & check-ins  *(renamed everywhere)*
Confession framing imports shame. The research is unambiguous: **shame
predicts relapse; guilt-about-behavior plus self-compassion predicts
recovery** (Tangney's shame/guilt distinction; Kristin Neff's self-compassion
work). Worse, for pornography specifically, **moral incongruence research
(Grubbs et al.)** shows that shame-laden framing amplifies distress and
compulsion independent of actual usage. v2 uses "reflection", "check-in",
and "setback" throughout — including in the database schema.

### 2. The Playbook: implementation intentions  *(new feature)*
**If-then planning (Gollwitzer's implementation intentions)** carries one of
the largest, most-replicated effect sizes in behavior change (meta-analytic
d ≈ .65). A plan written while calm — "If I'm still on YouTube past 11pm,
then I stand up and fill a glass of water" — outperforms in-the-moment
willpower because it pre-loads the decision. v2's intervention engine
**delivers the user's own words back to them** at high tiers instead of
generic advice. This is also the strongest agency-preserving move available:
the system becomes a courier for past-you, not an external authority.

### 3. Mood check-ins as a first-class signal  *(new feature)*
In Marlatt's lapse taxonomy, **negative emotional states are the #1
precipitant** — bigger than cue exposure. Browser telemetry cannot see
loneliness. v2 adds 10-second HALT-style check-ins (hungry / angry / lonely /
tired / stressed / bored, mood −2..+2) that feed `negative_affect` directly
into the classifier. The system asks, because it cannot infer.

### 4. The Abstinence Violation Effect is engineered against  *(new behavior)*
The **AVE** (Marlatt): after a lapse, the catastrophizing thought "I've blown
it" converts one lapse into a binge. This is the single most dangerous moment
in the whole loop, and most "streak" apps make it *worse* by resetting a
big number to zero. v2:
- the classifier has an explicit post-lapse `recovering` state with its own
  supportive, non-alarmist messaging (max one per 4 hours);
- the lapse debrief prompt is hard-constrained to normalize-without-
  minimizing and to end with one forward-looking plan;
- progress UI reports "days steady" alongside effort metrics (check-ins,
  interventions taken in) instead of a single fragile streak number.

### 5. Anti-alert-fatigue rules are load-bearing  *(formalized)*
**JITAI (just-in-time adaptive intervention)** research in mobile health is
explicit: effectiveness depends on *receptivity*, and over-prompting trains
users to swat notifications without reading. v2 hard-codes: a daily budget
(6), a minimum gap that **doubles after each consecutive dismissal**
(respecting "no" is how you keep the right to ask), a persistence check so a
single noisy spike can't fire a high tier, one-prompt-at-a-time, and a
user-controlled snooze that is always honored.

### 6. Urge surfing at tier 3  *(new intervention type)*
Bowen & Marlatt's **urge surfing** (mindfulness-based relapse prevention):
urges crest and dissipate in roughly 10–20 minutes if not fed. A delay
framed as "outlast it, then choose on purpose" preserves agency in a way
"stop" never can. v2's tier-3 messages teach the wave model explicitly.

### 7. Graded intervention tiers with de-escalation  *(formalized)*
Stepped care is standard in clinical delivery: smallest sufficient dose
first. v2 maps states to tiers (noticing → reflective question → urge surf →
playbook), de-escalates one tier when the trajectory is already cooling on
its own, and never moralizes at any tier. Concrete observations ("9 videos
in a row without a search") replace evaluative language — credibility
without judgment.

### 8. Learning from outcomes, not just declarations  *(expanded)*
v1 "learned" triggers from keyword-matching four hardcoded site names. v2
learns from three personal evidence streams: explicit annotations, **lapse
chains weighted by proximity to the lapse** (the on-ramp matters more than
the destination — chain analysis again), and accepted high-tier
interventions. Scores are EWMA-bounded with visible sample sizes, so the UI
can be honest about confidence.

---

## Honest limitations (worth knowing, not blocking)

- **Sentinel is a awareness tool, not treatment.** For compulsive sexual
  behavior that meets clinical thresholds (CSBD, ICD-11), the evidence base
  is CBT/ACT with a therapist, sometimes medication. The companion's prompt
  explicitly encourages professional support and never diagnoses.
- **Single-channel observation.** Phones are the obvious escape hatch; the
  architecture's device_id field anticipates more observers later.
- **Cold start.** The trigger map needs honest annotations and a few logged
  setbacks before trigger-pressure carries signal. The system is deliberately
  humble (low confidence, gentle tiers) until evidence accumulates.
- **Parasocial risk.** The companion is kept reflective and stateless-by-
  default partly so it stays a mirror, not a relationship substitute.
