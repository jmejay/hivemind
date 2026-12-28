---
name: visual-consistency
description: Use when checking whether screens look like one product, and before proposing any change to how a screen looks.
---
# Visual consistency

Consistent with what? Settle that first, then measure.

1. **Name the authority.** List what decides the style here, in the order the project gives: the person's dated words, approved pictures, the design guide, the design system. Give each one's version or commit. What most screens happen to do is a fact, not an approval. If two sources disagree or there is none, write a numbered decision and carry on with what is settled.
2. **Picture what is there.** Every screen in scope, from the running product, at the same size and in comparable states. Name the commit.
3. **Take an inventory with values:** type sizes and weights, colours, spacing, corners and borders, icons, control shapes, wording, motion. Read the values from the running result or the files. Do not guess them from a picture. One table: screen, element, value found, what the authority says.
4. **Check it can be read.** Measure text and control contrast against its real background, the busiest one included. Use the project's own standard; if it has none, use WCAG AA (4.5 to 1 for text, 3 to 1 for large text and controls) and say so. Nothing is told by colour alone. Text is legible at the smallest size and usual distance.
5. **Class each difference:** `breaks the authority`, `authority is silent` or `agreed exception` (who agreed, and when). Only the first is a fault.
6. **Rank them** by how often people meet them and how much they notice. Each one has its picture, the place in it and the value.
7. **Only now propose.** For a fault: the smallest change that brings it back. Where the authority is silent: a numbered decision with options, pictures and your recommendation.
8. **Say what you did not look at:** screens, states and sizes.

This says whether the screens agree with the authority. It does not say the style is good. That is the person's to judge.
