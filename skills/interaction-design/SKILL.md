---
name: interaction-design
description: Use when working out or changing how a person moves through a screen or flow: steps, controls, focus, feedback, errors and input devices.
---
# Interaction design

1. **Say who, what and with what.** Who uses it, what they came to do, where they are and which inputs they hold, from the project's record. Mark each assumption as one.
2. **Walk it as it is.** Do the task in the running product, by the same input a person has. Record each step: what was on screen, what you did, what came back. Count the steps. Save a picture of each place it goes wrong.
3. **List the problems before any idea:** where, what happens, what a person would expect, and the evidence.
4. **State table.** One row for each state of each screen: ready, focused, pressed, disabled, empty, loading, error, success, long text, interrupted and resumed. For each: what shows, what each input does, and where it goes next. A state that cannot happen says why.
5. **Every input the project supports.** With each one alone, every control can be reached and used, focus is always visible, starts somewhere sensible and moves in reading order, and back does the same thing everywhere. Say what happens when the person changes device halfway. Targets are large enough for the coarsest input.
6. **Answer every action.** Something visible happens at once. What takes time says so. What cannot be undone asks first, or offers a way back. An error says what happened and what to do next, and loses nothing the person entered.
7. **Leave nobody out.** No meaning by colour, sound or motion alone. It works with larger text and reduced motion, and with remapped controls where the project has them.
8. **Propose numbered options** with a picture of each key state, a recommendation, and the smallest version that can be tried.
9. **Write the acceptance checks** an engineer can build to and a reviewer can run: "From <state>, <input> shows <result>." One for each row of the state table that matters.

Walking it yourself finds faults. It is not a trial with people: until someone else has used it, write untested with people.
