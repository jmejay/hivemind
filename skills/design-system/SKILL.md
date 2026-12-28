---
name: design-system
description: Use when creating, extending or following a project's design system: its style rules, reusable components and approved screenshots.
---
# Design system

One place in the project that says what is approved and what to reuse.

**It belongs to this project.** Keep it where the project keeps design documents, named in its context index. Never bring in another project's style, values or pictures. If the project has none, propose the place and a first version small enough to be read in one sitting.

1. **Start from what exists.** Inventory the values and components in the code and on screen (the visual-consistency skill), and use the names the code uses.
2. **Write down the authority:** what decides, in what order, and where each source is.
3. **Values:** colours, type, spacing, corners, motion. Each has a name, a value and what it is for.
4. **Components:** each has a name, its purpose, its states, how each input works it, how it behaves at small and large sizes and with long text, what not to use it for, its path in the code, the screens that use it and its approved screenshot.
5. **Every entry has a status:** `approved` (the person's words and date), `proposed`, or `in use, not approved`. Only the person moves an entry to `approved`. You record it.
6. **Approved screenshots.** Take each from the running product, or label it a mock-up. Beside it: screen, state, input, size, commit, and who approved it and when. An approved picture is never overwritten: a newer approval is a new file, and the old one is marked superseded.
7. **Reuse before you add.** First an existing component, then a variant of one, then a new one. A new component says which existing ones were tried and why they do not fit.
8. **Where the document and the product differ,** report it with a picture. Do not quietly change either to match.
9. **Fonts, icons and pictures** have their source and licence written down.
10. **Give it a version.** Each change says what changed, which decision it carries out, and which components and screens it touches, so that the root can schedule them (Published and Downstream in the handoff skill). The root releases it. Work that builds on it uses the released version and names it.
