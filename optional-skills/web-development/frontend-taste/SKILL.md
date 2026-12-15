---
name: frontend-taste
description: Avoid generic frontend layouts and default motion.
version: 1.0.0
author: Antonio (wonderjae), Hermes Agent
license: MIT
platforms: [linux, macos, windows]
metadata:
  hermes:
    tags: [Frontend, Design, UI]
    category: web-development
---

# Frontend Taste Skill

Writes interface code with a few deliberate choices instead of a default template. It does not restyle an existing product the user already likes, and it does not ship a component kit.

The rules below are original. They are inspired by Taste Skill (`design-taste-frontend`) by Leon Lin, MIT licensed at https://github.com/Leonxlnx/taste-skill. That repository is a full website kit (starter page, photographs, icons, and Node checkers). This skill does not vendor that kit. Install the upstream skill when a marketing site needs its asset library and browser gate.

## When to Use

Load this skill when Hermes or the Grok Build CLI is about to build or restyle a page, and the user has not supplied a design. Leave an existing product's colors, type, and layout alone when the user says to keep them.

## Prerequisites

- A target surface (a page, a panel, or a component) and the stack it already uses.
- Permission to add motion. When the user has `prefers-reduced-motion: reduce`, ship the still layout.

## How to Run

1. Write down the one job of the screen in a sentence.
2. Make a visual reference before markup: a short written layout (regions, type sizes, one accent) or a generated image of that layout. Match the implementation to the reference.
3. Build with the project's existing components. Do not introduce a second design system.

## Quick Reference

| Avoid | Prefer |
|---|---|
| Centered hero, three equal cards, purple gradient, Inter everywhere | One composition taken from the content |
| Default modal fade and toast slide on every surface | One or two transitions with a named purpose |
| Motion that ignores reduced-motion | The same layout with animation off |

## Procedure

1. Read the surrounding UI before adding a component. Reuse its spacing, type, and color tokens.
2. Generate the visual reference, then implement. If the reference and the page disagree, change the page or the reference on purpose, not by drifting back to a template.
3. Keep motion short and specific. A badge can use a spring pop-in. A panel can reveal by moving a few pixels and fading. Do not put a generic fade on every modal and toast.
4. Wrap motion in `prefers-reduced-motion: reduce` so it becomes `animation: none` or an instant state.
5. If the stack is Tailwind, use it for spacing and type that the project already uses. Do not leave a page that is only `flex min-h-screen items-center justify-center` plus a card grid.

## Pitfalls

- A page with the ornaments removed and nothing put in their place looks empty. Replace a template with content, type, and one accent, not with a blank column.
- Restyling a product the user likes is out of scope. Match it.
- Do not copy Taste Skill's starter HTML, photographs, or scripts into the repo. Credit the project and follow the rules here.

## Verification

Compare the built screen with the reference. Check a reduced-motion setting and confirm the layout still reads. Name any motion you added and what it is for.
