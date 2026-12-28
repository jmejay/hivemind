---
name: visual-regression
description: Use when checking built screens against their approved pictures after a change, in the states, inputs and resolutions people really meet.
---
# Visual regression

1. **Say who you are.** The independent check is made by someone who neither designed nor built the change. If you did either, put that first: the root still needs another pair of eyes.
2. **Fix both sides.** The commit under review and how it was built; the approved pictures and design version it is held to. The right side of the comparison is what was approved, never the previous build: that shows what changed, not whether it is right. Where nothing is approved, the result is `no baseline`. Your picture is then a candidate for the person to approve.
3. **Write the matrix before you run it:** screens, states, inputs and resolutions. Take the states from the design's state table and the sizes from what the project supports: smallest, largest, most common, an unusual shape, larger text, the longest language. If that is too many, say which you chose and what you left out.
4. **Get to each state the way a person reaches it,** by the real input, in the running product. A state you forced, or a mock-up, is labelled so.
5. **Make it repeatable.** Fixed data, clock and seed; fonts and pictures loaded; motion settled or stopped at a named moment. Take one state twice first: the difference between the two is your noise.
6. **Save every picture** where the project keeps review pictures, numbered by pass, named by screen, state, input and size. Never overwrite an earlier pass or an approved picture.
7. **Compare, and look.** Approved and built side by side, the difference picture, and the figure with the tolerance you set beforehand. Open them. A figure alone neither passes nor fails a screen.
8. **Check what a still cannot show:** focus moving, pressed states, scrolling, changing size while open, changing input halfway.
9. **Give each cell of the matrix one result:** `matches`, `regression`, `approved change` (name the decision), `needs a decision`, `no baseline` or `not seen` (and why). A cell you did not open is `not seen`.
10. **Never update a baseline to pass.** A new baseline is the person's approval: a numbered item under Decide, with both pictures.

You report. The engineer who owns the code fixes. After a fix, run the failed cells again and every other screen that uses the same component.
