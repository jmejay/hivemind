---
name: sampled-engine-sound
description: Use when making or changing an engine sound that the game plays from samples: loops, layers and one-shots, recorded or rendered beforehand.
---
# Sampled engine sound

A sampled voice is a set of short sounds that the game repitches and blends as the revs and the pedal move. The samples may be licensed recordings or renders from a synthetic source of the project's own. The method is the same. The paperwork is not (the audio-sources skill).

1. **The person's words are the specification.** Write the brief in them: what kind of car, what it must and must not do. Take tickover and redline from the game's own data, and ask for any fact that changes the beat.
2. **Turn each word into something measured, and say which number stands for which word.** Then change one cause at a time.
3. **Ask what the platform allows before choosing how to deliver.** A sound worked out live may need a native library on every system the game ships on. Samples need none. The way in can decide the design.
4. **Write down what the game tells the sound** (revs, pedal, limiter, how often), record one drive of it, and replay that same record through every candidate. A comparison on two different drives says nothing.
5. **Judge moments, not loops.** The drive has tickover, a gentle pull, the gear changes as the game really does them, a long steady cruise to judge fatigue by, a hard pull, a lift, the rev limiter and coming to rest. A voice that is right at steady revs can be wrong at every one of those.
6. **Baseline first.** Make the reference clips again before changing anything, and compare them by hash. On another machine the bytes may differ, so keep checks that travel: loudness, peak, no bad numbers, revs heard against revs asked for.
7. **Split before you tune.** Keep exhaust, intake and mechanical sound apart where the source allows. Measure which one leads in each part of the drive and which carries the fault, before moving any level.
8. **Build the sample set from steady states:** a grid of revs and load. Record what each sample is: revs, load, source, how it was made.
9. **Check the sampled voice against what it was made from.** Play the recorded drive through the set offline, exactly as the game will, and compare part by part: revs, level, more pedal louder, nothing rising after a lift-off.
10. **Count the cost in two places:** on the game's own thread and on the sound thread, with the whole game running, on the slowest machine it supports. Count memory for the set and every voice playing at once, rivals included.
11. **Keep every earlier voice reproducible.** A new voice is a new name, and a hash for each clip shows nothing else moved. Then the listening checks (the loudness-listening-qa skill), and the person listens.

## Not yet proven

These are hypotheses, not findings. Each is what a worker expected before measuring it (banger-rally, 28 December 2026, `docs/research/audio-specialist-handoff.md` at `8765d8d`, items H1 to H7: all unmeasured on that date). Test the ones you rely on, and say which in your handoff.

- *Hypothesis:* loops stored by crank angle, each a whole number of engine cycles at the same number of samples for each cycle, stay in step, so the firing beats of two loops being blended do not cancel.
- *Hypothesis:* loops that are in step want straight-line gains when blended, not equal-power ones. What is not in step (hiss) then dips half-way. A slow sweep through the revs will show which law is least wrong.
- *Hypothesis:* a sound not tied to the crank, such as a turbo's whistle, cannot live inside a pitched loop. It wants a layer of its own with its own pitch.
- *Hypothesis:* two load layers (foot down, foot off) may not be enough. A steady cruise is neither.
- *Hypothesis:* a steady loop cannot hold the moment after a change: the hush on lifting off, a swell, a turbo coming up. Those want a few numbers for each voice, fitted to how the source responds to a step.
- *Hypothesis:* the engine's own mixer can do all of it, with no sample worked out in script. Which of its stream types keeps loops in step has to be found by trying.
- *Hypothesis:* a loop must be long enough that its pattern is not heard coming round. Uneven burning makes a short loop into a rhythm.
