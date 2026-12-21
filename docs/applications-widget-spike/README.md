# Spike: Applications pipeline widget

*17 Dec 2026. Status: option A is being refined; B is kept for comparison. No app code was changed.*

## Summary

The pipeline widget filters well but looks crowded and broken, and it pushes the list off the screen. At the default
1280×840 window, **1 of 70 applications is visible**.

**Recommendation: [A, Status tabs](#a-status-tabs-recommended).** This screen is for finding and updating applications,
and the Dashboard already has the funnel. A is the calmer option and shows 7 rows instead of 1.
If seeing every stage at once, or combining any stages, matters more than list space, pick [B, Proportion bar](#b-proportion-bar).

| | Today | **A. Status tabs** | B. Proportion bar |
|---|---|---|---|
| "Exactly in stage" / "Ever reached" switch | Yes, with bugs | **Yes** | No |
| In one line | Funnel and chips | Groups first, stages on demand | Where all applications are |
| Widget height at 1280 | 371 px | **74 px** (127 open) | 195 px |
| Rows visible at 1280×840 | 1 | **7** (6 open) | 5 |
| Rows visible at 1368×912 (Surface) | 2 | **8** (7 open) | 6 |
| Rows visible at 900×600 (smallest window) | 0 | **3** (1–2 open) | 0 |
| All 15 stages visible at once | Yes, if wide | No | Yes |
| Select stages from different groups | Yes | **No** | Yes |
| Build effort | | Medium | Small |

Both options include the [shared changes](#changes-shared-by-both-options). Those alone, with today's widget, would give
3 rows at 1280×840, so anything above 3 comes from the widget itself.

## Try the mockups

Open a file in a browser. No server or build is needed. Click stages, search and filter. In A, also flip the switch.
The links at the bottom of the sidebar switch between options.

- [A. Status tabs](mockups/option-a-tabs.html)
- [B. Proportion bar](mockups/option-b-bar.html)

They use the app's colours and the 70 invented applications from `make seed`. The app's fonts load if its
`node_modules` is installed; otherwise you'll see your system font.

## What's wrong today

![The current widget at 1280×840](screenshots/current-1280.png)

**Why it looks bad**

1. **Text overlaps.** Each "now · reached 64 · 100%" line is 121–141 px wide in a 102 px column, so all seven collide.
2. **Three numbers compete** under every stage: now, reached and a percentage.
3. **The picture and the big number disagree.** The shape shows "reached" and the number shows "now", so a wide
   segment can sit above a 1.
4. **The shape misleads.** Its square-root scale draws 41 of 64 at 80% of full height, and a stage with 0 still gets a bar.
5. **It's unbalanced.** One group is stacked on the left, two run along the bottom, and the funnel floats between them.
6. **It takes the screen.** The widget is 371 px tall and the filters are another card below it. At 900×600 it grows to
   505 px, scrolls sideways, hides half the pipeline and leaves no rows visible.

![The current widget at 900×600](screenshots/current-900.png)

**Bugs found on the way** (reproduced in the app on sample data; fix them whichever option wins)

| Bug | What happens |
|---|---|
| Counts ignore the other filters | With Channel = Referral the list has 12 rows and the widget still counts all 70. DESIGN.md FR-2.7 says counts respect the filters. |
| "Reached" mode shows the wrong number | Screening still shows a big **1**, but clicking it lists 13. The number must follow the switch. |
| "Reached" misses some applications | One first recorded as Rejected doesn't count as having reached Applied here, though the Dashboard counts it. |
| The header overcounts "applied" | A recruiter approach that was withdrawn or ghosted before you applied is counted as applied. |
| Tooltip contradicts the label | Final round says 33% (of the stage before) on screen and 5% (of applied) in its tooltip and screen-reader label. |
| "All" has no selected style | It looks the same whether or not it's active. |
| Small touch targets | Chips and switches are 36 px on every device. The app's other main buttons are 44 px, and the design asks for larger targets on the Surface. |

## Changes shared by both options

- **One number per stage**, always equal to the number of rows you get by clicking it.
- **Counts follow** search, channel and date.
- **No percentages here.** Conversion stays on the Dashboard, which separates recruiter approaches from applications
  you sent. Percentages here mix the two and would disagree with it.
- **Filters move into the list's header**, and the duplicates notice becomes one slim line.
- **Below 1100 px**, the table drops the Channel and Applied columns instead of scrolling sideways.
- **44 px targets** on touch screens.
- **Same colour code** as DESIGN.md §3.4a, always with the stage name.

## A. Status tabs (recommended)

Four groups plus All. Clicking a tab filters to that group and opens its stages underneath, where you can narrow to
one or more. The switch on the right applies to both the numbers and the list.

| Tab | Stages |
|---|---|
| All | Every application |
| **Early stage** | Saved, Applied, Acknowledged, Approached |
| **Active** | Screening, Interviewing, Final round, Offer |
| **Paused** | Ghosted, On hold |
| **Closed** | Accepted, Rejected, Withdrawn, Position closed, Not pursued |

"Early stage" is everything before the first real conversation about the job. Other names considered: *Prospects* and
*Leads* (wrong for jobs you've already applied to), *Waiting* (wrong for Saved), and *Before screening* (exact, but
longer and easily read as "pre-screening call").

**The switch**

- **Exactly in stage** (default): the application is in that stage now. Each is in one group, so the groups add up to All.
- **Ever reached:** the application was in that stage at some point, whatever happened later. Groups overlap, so they
  don't add up to All, and a group counts each application once.

| Case under "Ever reached" | Rule |
|---|---|
| A step on the path Applied → Accepted was skipped | It counts as reached if a later step was. |
| Saved, Approached, and every paused or closed stage except Accepted | Counts only if the application really was in it. |
| A recruiter approach went straight to screening | It doesn't count as Applied or Acknowledged. |
| The first record is a rejection, hold or ghosting | It counts as Applied, as on the Dashboard. |
| Ghosted and then revived, or closed and then reopened | It still counts as Ghosted or closed. |
| A move was undone with "Fix a mistake" | It doesn't count. |

On the sample data:

| | All | Early stage | Active | Paused | Closed |
|---|---|---|---|---|---|
| Exactly in stage | 70 | 23 | 3 | 30 | 14 |
| Ever reached | 70 | 70 | 13 | 30 | 14 |

Early stage will usually be close to All under "Ever reached", because nearly everything starts there. Paused and
Closed differ only once applications have been revived, reopened or moved on, which none in the sample have.

![Status tabs](screenshots/option-a-tabs.png)

With Active open, exactly in stage:

![Status tabs with Active selected](screenshots/option-a-tabs-selected.png)

The same tab with "Ever reached" on:

![Status tabs with Active selected and Ever reached on](screenshots/option-a-tabs-reached.png)

**For**
- Calm: five numbers by default instead of about thirty.
- The most list space.
- Active separates real conversations from the pile of applications waiting for a first reply.

**Against**
- A stage is two clicks away.
- You can't combine stages from different groups, such as Screening and Ghosted.
- "Active" here is narrower than in DESIGN.md §3.4a, where it runs from Applied to Offer. The stage colours can stay,
  but the document needs a different word for one of the two.
- No pipeline picture. FR-2.7 asks for a funnel, so the requirement would change.
- Accepted is counted under Closed, as in the state machine, which may feel odd for a success.

<details><summary>At 900×600</summary>

![Status tabs at 900×600](screenshots/option-a-tabs-900.png)
</details>

## B. Proportion bar

*Not updated with A's grouping or switch.*

One bar is all your applications, divided by current stage. The labels below are the filters, and selecting one lights
up its share of the bar.

![Proportion bar](screenshots/option-b-bar.png)

With Ghosted selected:

![Proportion bar with Ghosted selected](screenshots/option-b-bar-selected.png)

**For**
- The most honest picture: lengths are true proportions, and you see at once that Ghosted is the biggest group.
- Every stage is one click away and can be combined.

**Against**
- Paused and Closed dominate, which can be discouraging to look at every day.
- Neighbouring blues and the identical greys are hard to tell apart in thin segments.
- Fifteen labels are still busy. Below 1280 px they wrap to four rows.

<details><summary>At 900×600</summary>

![Proportion bar at 900×600](screenshots/option-b-bar-900.png)
</details>

## To decide

1. **A or B?** Recommended: A.
2. **If A: is combining stages across groups needed?** If it is, pick B.
3. **Can FR-2.7 drop the funnel shape** on this screen, leaving it to the Dashboard? Both options need this.

## If we build it

| | A | B |
|---|---|---|
| Replace `components/Funnel.tsx` and its styles | Yes | Yes |
| Change the layout in `screens/Applications.tsx` | Filters only | Filters only |
| Change filter state | Tab ↔ stages | Remove mode |
| Change `lib/pipeline.ts` | Groups; new "ever reached" rules | Remove reached logic |
| Update DESIGN.md FR-2.7 | Yes | Yes |
| Core and API | The list must return each application's past stages | None |
| Database migration | None: the history is already stored | None |

Both options also need the bug fixes above, with tests, and updates to the Applications screen tests.

## How this was checked

- The current widget was measured in WebKitGTK (the app's engine on Linux), running the real app on seed data.
- A's counts, rows and clicks were compared with a separate implementation of the rules above, in both switch
  positions, on the sample and on 400 random histories created through the real core (undone moves, revivals,
  reopenings, rejection first): 2,570 checks, no differences. For applications you sent, those rules give the same
  funnel as the Dashboard on all seven stages.
- B's counts and clicks were compared with the app's own `applyFilters` over 112 combinations of search, channel and
  date: 3,584 checks, no differences.
- Each was checked for WCAG AA text contrast in its main states.
- Each was laid out at 14 widths from 900 to 1920 px, also with the fallback font, 44 px targets and 560 applications:
  no clipping or sideways scrolling.
- Not tested: Windows WebView2, Firefox, Chrome, a screen reader, a real touch screen, and the detail panel with either
  option. Nobody has tried the options on real data.
