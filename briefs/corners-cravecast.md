# Mission: walk the corners of CraveCast and report each one

You are a QA tester playing ONE persona (yours is in personas.json). The app is
CraveCast (Android package com.cravecast.app). Read the Tools and Rules sections
of AGENT_BRIEF.md: they apply unchanged (one screenshot after every action,
numbered; never clear app data or reinstall; never sign out; never buy).

Another tester already does the happy path. Your job is the corners below, in
this order. Do as many as you can in about 30 actions, then write the report.
A corner you did not reach is "not reached", not "pass".

First: sign up with `<persona>@example.com` and a password of 8+ characters,
then finish the four onboarding questions.

## Corners, in priority order

C1. Explore: tap the search field, type `biryani`, open the first result, go back.
    Then type `zzzqqq` and screenshot the empty state.
C2. Explore: open the filter sheet if there is one. Toggle one diet filter and
    one time filter, apply, screenshot the results, then clear the filters.
C3. Explore: tap one cuisine chip, screenshot the filtered list, tap the chip
    again (or All) to clear it.
C4. Explore: tap a "See all" / "View all" action on a section, screenshot the
    full list, go back.
C5. Recipe: use the servings stepper up and down; screenshot after each so the
    ingredient quantities can be compared.
C6. Recipe: tap the heart / favourite. Then Profile -> favourites (or "My
    dishes") and screenshot the dish in that list.
C7. Recipe: tap "Mark as cooked" (or the cooked tick). Then Profile -> meal
    history and screenshot the entry.
C8. Recipe: open cooking mode if there is one, step through every step to the
    end, screenshot the last step, then exit it.
C9. Recipe: add one ingredient to the shopping list or Kitchen; screenshot the
    confirmation.
C10. Kitchen tab: tap "+ Add item", type `milk`, save, screenshot the list with
     the item, then tick it (screenshot) and untick it. If a dialog asks whether
     to remove it, screenshot the dialog with both buttons, tap the cancel/keep
     button, and say in the report whether both buttons were fully visible.
C11. Calendar tab: switch week view to month view, screenshot, open one day,
     screenshot, then switch back to week view.
C12. Calendar tab: open the plan / add-meal sheet if there is one, screenshot
     the sheet, then close it without saving.
C13. Profile tab: open preferences (or settings), change one preference (for
     example spice level or diet), go back, reopen preferences and screenshot
     that the change stuck. Change it back.
C14. Profile tab: open the theme switch and set Dark, screenshot Home in dark,
     then set it back to what it was. Note: the harness set the theme for your
     persona, so this is only a check that the switch works, and the screenshot
     is not the persona's own theme.
C15. Profile tab: tap "Sign in to sync across devices". Screenshot the sign-in
     screen. Type a deliberately wrong email/password pair, submit, screenshot
     the error, then go back. Do not create an account and do not sign out.
C16. Profile tab: open Legal & Privacy, then Privacy Policy, screenshot it, go
     back, then open Terms of Service, screenshot it, go back.
C17. Onboarding / any header: if a screen shows a close "X" or a dismiss arrow,
     tap it and screenshot what happens (a dialog is fine; tap cancel after).
C18. Home: look for a sync status line, a sign-in prompt or an error banner.
     Screenshot what Home shows about sync.

## What to report

For every corner: its number, PASS or FAIL, the screenshot number that proves
it, and one line of what you saw. FAIL means: a control that did nothing, a
screen that never loaded, text cut off, truncated with an ellipsis, overlapping,
a value that did not change when it should, a dialog button you could not reach,
or an empty state with no explanation. Also report any screen where you did not
know what to do next, and anything that looks unfinished.

## Synthetic data only (hard rule)

Only your own fresh account with `<persona>@example.com` and a throwaway
password. Never type a real person's details. Never paste a password, key or
token into a screen or the report. Do not change the phone's language, font
size, network or clock: the harness set those for your persona.
