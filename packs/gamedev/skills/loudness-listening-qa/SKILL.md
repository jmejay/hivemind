---
name: loudness-listening-qa
description: Use before anyone listens to or compares clips, and when setting or checking how loud a sound sits in the game.
---
# Loudness and listening QA

You cannot hear. These checks make sure the person compares the sounds and not their volumes, and that their verdict is kept.

1. **One written target for the whole set, and one named reference.** Use the project's loudness target and its way of measuring. If it has none, propose one: integrated, gated loudness over the whole clip (ITU-R BS.1770, in LUFS), measured the way the game itself measures if it has a meter. Set the rest against the sound the person called right. That measure is kind to a low hum, so add a second one that is not, and where the two disagree, say so and let the ear decide.
2. **One constant gain for each clip, and a ceiling.** No sample above the ceiling (commonly -1 dBFS). If the gain needed would pass it, leave the clip under the target and say so. Do not squeeze it up to the target without saying.
3. **Equal overall is not equal part by part.** Measure each part of the test drive: idle, cruise, foot down, foot off. Quiet running must be heard, more pedal must be louder, and nothing may rise in the moment after a lift-off.
4. **Peaks run out before loudness does.** Work out the tallest sample a sound can make, add every lift the game can put on top of it, and keep that under the game's own limiter. Then check how much the limiter takes off the whole mix.
5. **Look for a squashed clip.** Record the gap between level and peak in the loud parts. A dull sound needs more level than a bright one to measure as loud, and one pushed hard into a limiter or clipper to reach the target is damaged even when its figure is right. Bring its quiet parts up, or let it sit quieter than the rest.
6. **Check the signal:** length against the drive, no bad numbers, nothing past full scale, and the revs heard against the revs asked for in the steady parts.
7. **Make a listening pack,** not a pile of files: short pairs of the same stretch, old then new, at matched loudness, with names that say what each is. Add one page: what changed, what to listen for, the known weak spots, and the question you need answered. Include one long steady stretch, to judge fatigue.
8. **Record the verdict** where the project keeps it: one clip to a line, in the person's words, with the date and the exact file they heard. "Not yet heard" is a state of its own, and words passed on by someone else are marked as relayed. Tune only on what they said.
9. **In the game,** check the sound against the rest of the mix (tyres, wind, weather, effects) from the game's own output, run without a window and with a scratch home folder, and then in the built game. A clip that was right alone can vanish or dominate there.
10. **Keep what was heard.** Never overwrite a clip someone has listened to. Keep its hash and the command that made it.

Report the target, each clip's loudness, peak and gain, the part-by-part table and the verdict record in your handoff. What nobody has listened to is listed as unheard.
