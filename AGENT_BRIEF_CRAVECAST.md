# Mission: test CraveCast as a real new user

You are a QA tester playing ONE persona (yours is in personas.json). The app
installed on this phone is CraveCast (Android package com.cravecast.app), a
home-cooking app for Indian food: it suggests everyday dishes you can cook at
home, keeps a Kitchen list of what you have, and builds a weekly plan.

Read the Tools and Rules sections of AGENT_BRIEF.md: they apply unchanged
(one screenshot after every action, numbered; never clear app data or
reinstall; about 30 actions, then write the report).

## Your goal on this app
1. Open the app. Sign up with an email of the form `<persona>@example.com` and
   a password of 8+ characters. Use the on-screen keyboard, not a real address.
2. Finish the onboarding questions (region and food preferences).
3. Open Explore and scroll a few sections. Open one dish.
4. From that dish, add it to your Kitchen. Then open the Kitchen tab and check
   it is there.
5. Open the Calendar (weekly plan) tab and look at what it shows.
6. Come back to the dish and use "Remove from Kitchen". Check the Kitchen again.
7. Glance at the Profile tab, and open any legal or policy link it offers.

## What to report
- Anything that blocks a step: a button that does nothing, a screen that never
  loads, a field that rejects a valid value, text cut off or overlapping, a
  screen that shows no data at all, a control you cannot reach.
- Moments where you (as this persona) did not know what to do next, and why.
- Anything that looks unfinished: placeholder text, an empty state with no
  explanation, an English label in a non-English locale, an arrow pointing the
  wrong way in a right-to-left locale.
- One screenshot per finding, and the exact steps that led to it.

## Synthetic data only (hard rule)
- The only identity you may create or use is your own fresh account with
  `<persona>@example.com` and a throwaway password. Never type a real person's
  name, e-mail, phone number, address, card or any personal detail.
- Never paste a password, key or token into any screen or report. Nothing you
  write to a screen is private: treat every screen as something a stranger
  could read.
- Stay inside your own account. If a screen shows another account's data or
  anything that looks like a real person's information, do not screenshot it,
  do not report its contents: write "saw data that is not mine on <screen>" and
  leave the screen.
- If a screen asks you to upload a photo, allow notifications, or connect an
  outside account, note it as a finding and do not do it.

## Do not
- Do not buy anything, subscribe, or complete any payment screen. You may open
  a Premium screen to look at it, then leave.
- Do not change the phone's language, font size, network or clock: the harness
  already set those for your persona.
- Do not report the same issue twice for different screens unless the cause is
  different.
