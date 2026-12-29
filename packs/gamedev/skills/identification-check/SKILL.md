---
name: identification-check
description: Use when a vehicle is about to be modelled from a concept, or its concept has changed, before any modelling starts.
---
# Identification check

People who draw a vehicle know what it is meant to be, so they stop seeing what else it looks like. This check asks two strangers what they recognise. It comes before any modelling, blockout included, because a shape is cheap to change in a picture and dear to change in a model.

**It is needed** for every new vehicle, every remodel, and every concept whose shape or features have changed. A concept with no recorded result has not been checked. A repair that keeps the checked shape needs no new check.

**Who does what.** The artist prepares the picture and holds the modelling. The root starts the reviewers, sorts the result, logs it and releases or holds. The person decides what is ambiguous, and everything about a picture they have approved.

## Prepare the picture

1. **One picture with every view the concept has,** at full size. It shows the concept alone: no reference photos, no earlier version, no other vehicle.
2. **Crop away titles, captions, notes and swatch labels.** Change nothing on the vehicle itself, lettering included: players will see that too.
3. **Save it as a new picture under a neutral file name,** such as `picture-1.png`, and without hidden text: a generated picture can carry its prompt in its metadata.
4. **Send the root** its path, and the concept's own path and commit. Then hold the modelling and carry on with what does not depend on the shape, such as measuring budgets or setting up cameras.

## Ask

**Two fresh `visual-reviewer` terminals for each concept.** Each gets a copy of the picture in an empty folder of its own, outside the project. Neither sees the other's answer, and neither has reviewed any version of this vehicle before. They get no references, no names, no brief, and no word about why they are asked. Terminal and folder names give nothing away either. `routing.md`, section 6, has the two commands. Ask both exactly this:

> What, if anything, do you recognise the vehicle in this picture as? If you recognise a specific one, name it, say how confident you are (low, medium or high), and list the visible features that make you say so. If more than one comes to mind, list each, most likely first. If nothing, say so.

An answer that is `unverified` or marked as not blind does not count. Log it and start one new reviewer in its place. Never ask again until the answers suit you: a picture gets two answers that count.

## Sort the result

A **specific** vehicle is a named model, real or from another work. A kind, a period or a country ("a small 1970s hatchback") is not.

| Result | When | What happens |
|---|---|---|
| `none named` | Neither answer names a specific vehicle | Modelling may start, once the concept has whatever approval the project asks for |
| `converging` | The same specific vehicle is in both answers, whatever the confidence and wherever it stands in the list | Modelling is held. While nobody has approved the picture, the artist goes back to the features both reviewers cited, then to those only one cited, and changes the concept's shape there, not only its badge or colour. The new version gets a new number and a full new check by two new reviewers. Once the person has approved it, nothing is changed: they get the picture, both answers and what gives it away, and decide |
| `ambiguous` | Anything else: one names a vehicle and the other does not, they name different ones, or they share a maker and not a model | Modelling is held. The root shows the person the picture and both answers with a recommendation, and the person decides: go on, or change it and check again |

- **A result belongs to that exact picture.** Change the concept's shape or features, and it needs a new check. An approved one changes only on the person's word, and the new version needs their approval too.
- **Keep the evidence:** the picture, both answers word for word and the result, where the project keeps review pictures. Keep every round. The log line is in `routing.md`, section 6.
- **Later reviewers are told nothing** about earlier rounds, the names that came up or what changed.

## What it is not

- **Not a check of the model.** Whether the model matches its concept is another question, asked later with the reference-match skill and a blind look at the pair. Neither result stands in for the other: a faithful model of a recognisable concept is still recognisable. If strangers name a real vehicle from the model, nothing on it that the approved picture shows is changed. That goes to the person too.
- **No promise in law.** However it comes out, it is not a legal opinion. It says what two reviewers recognised in one picture, and no more. Never write that a design is original, safe, cleared or free of infringement because of it. A question of rights goes to the person.
