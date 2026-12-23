---
name: loop
description: "Repeat a task in this chat: on a fixed timer (/loop 10m check the build) or at a pace the agent chooses (/loop keep an eye on the export). Use when the user asks to check something again and again, watch for a change, keep polling, or run a command every so often ('check the deploy every 5 minutes', 'keep running /review'). Not for a task that runs once."
argument-hint: "[interval] [prompt]"
license: Apache-2.0
metadata:
  version: '2.0'
  aliases: proactive
  icon: repeat
  keywords: loop, repeat, recurring, every, interval, poll, keep checking, check again, self-pace, watch, babysit, until done
---

# /loop: repeat a task on a timer or at your own pace

The input below is an optional interval followed by the task to repeat. Work out which parts are there, then set up the repeat.

## Reading the input

Check these in order and use the first that applies:

1. **The interval comes first.** The first word looks like a number with a unit, matching `^\d+[smhd]$` (`30s`, `5m`, `2h`, `1d`). It is the interval, and everything after it is the task.
2. **The interval comes last.** The input ends in "every" plus an amount of time: `every 20m`, `every 5 minutes`, `every 2 hours`. That phrase is the interval; take it off the end, and the rest is the task. "Every" followed by anything other than a time is part of the task.
3. **No interval.** The whole input is the task, and you choose when to come back (see "Self-paced mode").

When there's no task at all (nothing typed, or only an interval), go to "No task: the default" at the end.

| Input | Interval | Task | Why |
|---|---|---|---|
| `5m /review` | `5m` | `/review` | rule 1 |
| `check the deploy every 20m` | `20m` | `check the deploy` | rule 2 |
| `run tests every 5 minutes` | `5m` | `run tests` | rule 2 |
| `check the deploy` | none | `check the deploy` | rule 3, self-paced |
| `check every PR` | none | `check every PR` | rule 3: `check every PR` → no interval, because "every" isn't followed by a time |
| `5m` | `5m` | none | the default, on a fixed timer |
| (nothing) | none | none | the default, self-paced |

## Offer a scheduled task first

A loop belongs to this chat. It only runs while Multilo is open, a run that falls while Multilo is closed is skipped, and the loop ends after 30 days. A scheduled task has none of those limits. So before you schedule anything, see whether a scheduled task fits better. It does when either of these is true:
- the interval from rule 1 or 2 is **≥60 minutes**, or
- the input talks about days, whatever rule matched: "every morning", "daily", "every day", "each night", "every weekday".

If so, ask with AskUserQuestion before doing anything else:
- `question`: "This loop skips runs while Multilo is closed and ends after 30 days. Set it up as a scheduled task instead so it keeps running?"
- `header`: "Schedule"
- `options`: `[{label: "Scheduled task (recommended)", description: "Keeps its schedule with no end date, runs a missed run when Multilo opens, each run in a new chat"}, {label: "This chat only", description: "Runs in this chat while Multilo is open, for up to 30 days"}]`

**They choose Scheduled task.** Call ScheduledTask (load it with ToolSearch if it isn't loaded yet) with:
- `action: "create"`;
- a short `name`;
- a 5-field `cron` in local time, no more often than hourly. For "every morning", `0 9 * * *` is a sensible time; only ask for one if the time clearly matters.
- a `prompt` that makes sense on its own. Each run starts in a fresh chat that knows nothing of this one, so say exactly what to check and where.

Tell the user what you set up, when it first runs, and that they'll find it on the Scheduled page. **Then stop.** Nothing further from this skill applies: no CronCreate, no ScheduleWakeup, and don't run the task now.

**They choose This chat only.**
- With an interval of 60 minutes or more from rule 1 or 2: carry on below with that interval.
- With daily phrasing only (rule 3, so no interval was given): do NOT schedule anything. A self-paced loop comes back at most an hour apart, so it can't keep a daily rhythm in this chat. Say so, and suggest either a scheduled task or `/loop` again with an explicit interval (`/loop 1d <task>` or `/loop 1h <task>`). Then stop.

**Neither condition applies:** carry on below.

## Fixed-interval mode (rules 1 and 2)

Turn the interval into a 5-field cron expression:
- `m` minutes, `h` hours, `d` days;
- `s` seconds are rounded up to a whole minute.

For example, `5m` is `*/5 * * * *`, `1h` is `0 * * * *` and `1d` is `0 0 * * *`. An interval that doesn't divide its unit evenly (`7m`, `90m`) has no exact cron form: round it to the nearest one that does, and tell the user what you used.

1. Call CronCreate (load it with ToolSearch if it isn't loaded yet) with the `cron` expression, the task as `prompt`, word for word, and `recurring: true`.
2. Confirm in a few lines:
   - what will run, its cron expression and how often that is in words;
   - that recurring jobs auto-expire after 30 days and only run while Multilo is open;
   - that you'll end it yourself once there's nothing left for it to do, and that the user can stop it sooner by asking (with CronDelete), giving the job ID.

   If you didn't ask the scheduled-task question above, end with this line on its own, in italics: `_Runs in this chat while Multilo is open · For a schedule that keeps running, ask for a scheduled task_`. If you did ask, leave it out.
3. **Run the task now.** Don't wait for the first tick. A slash command goes through the Skill tool; anything else, just do.
4. **After each run, check whether there is still a reason to repeat.** A fixed timer keeps firing until something stops it, so stopping it is your job. The user asked for repeats, so doing the task once, however well, is never the reason to stop: "tell me how many lines log.txt has" every minute goes on after each count. End it only when:
   - the task was waiting for something ("until", "when", "once it's done"), and that has happened;
   - more runs can't get any further: what it checks is gone, or the same failure keeps coming back and waiting won't fix it;
   - the user asks you to stop.

   To end it, call CronDelete with the job ID, stop any Monitor you started for it, and tell the user the outcome: that the loop has stopped, and why. Don't ask first; they can start it again with /loop.

   Keep it running when the task names nothing to wait for, when a run simply found nothing new, when it is a standing routine such as a reminder or a regular report, or when the user said how long to go on. The no-task default is a standing routine too: a quiet check, or a loop tasks file that isn't there this time, doesn't end it.

## Self-paced mode (rule 3, no interval)

You decide when the next run is due. It can be after some time has passed, or when something you can watch for happens.

1. **Run the task now.** A slash command goes through the Skill tool; anything else, just do.
2. **Watch for the event, if that's what the next run waits on.** For example, a long command finishing, a line appearing in a log, or a file changing. Unless a Monitor for it is already running, start one now (Monitor, `timeout_ms` up to 1800000). When it reports, this loop wakes straight away, without waiting for the ScheduleWakeup time.
   - A Monitor lasts at most 30 minutes and tells you when it ends. On later runs, look at the "Background commands" block first, and only start a new Monitor if none for this is still running.
   - A background command or subagent finishing wakes the loop in the same way.
3. **Decide whether to go round again.** If the task needs another run, call ScheduleWakeup with:
   - `delaySeconds`. With a Monitor running, this is only the fallback for when nothing happens; 1200–1800 seconds is usually right, and waking more often than the task needs wastes work. Without a Monitor, it's the rhythm itself; choose it from what you've seen so far. Either way, follow the tool's own guidance on delays.
   - `reason`: one short sentence saying why you chose that delay.
   - `prompt`: the user's original /loop input, exactly as typed and prefixed with `/loop `, so the next run comes back to this skill. If they typed `/loop check the deploy`, pass `/loop check the deploy`.
   - `noop`: `false` when this run did something worth keeping, `true` when it only found that nothing has moved yet.

   If the task doesn't need another run, end the loop (step 6). Only schedule another run when this one shows it's needed.
4. **Confirm briefly when you set the next run.** Say that you're pacing it yourself, whether a Monitor is what will wake you, that you've already run the task once, and how long the fallback is. A line or two the first time; one line on later runs.
   - Write this confirmation before you call ScheduleWakeup, and make that call the last thing you do.
5. **Woken by a background task or a Monitor rather than the timer?** Deal with what happened as part of the loop's task, then decide again.
   - To go on: call ScheduleWakeup with the same `prompt` and a 1200–1800 second `delaySeconds`. The Monitor still does the waking; the timer is only the fallback.
   - If the event means the work is done: end the loop (step 6).
6. **To end the loop:** call ScheduleWakeup with `stop: true` (no other fields), and stop any Monitor you started with TaskStop. Do this when:
   - the task is done;
   - more runs won't get any further;
   - the user asks you to stop.

   Before that call, tell the user the outcome: that the loop has stopped, and why. A stopped loop has no later run to say it in.

   Ending is normal: the user can start again any time with /loop.

The user can also stop a loop that's waiting by pressing Esc in the empty message box, or Stop while a run is going.

## No task: the default

With no task, each run works through the user's own loop tasks if they've written any, and otherwise does the general check below.

**The loop tasks file.** Look for these, in this order, and read the first one that exists:
1. `.multilo/loop.md` in the project;
2. `.claude/loop.md` in the project;
3. `~/.claude/loop.md`.

Read at most its first 25,000 bytes. If it's longer, tell the user it was cut short, and suggest they keep the list brief. When the file exists, its tasks replace the general check on every run. Each run reads it again, so changes apply from the next run.

**With an interval (fixed timer).** Turn the interval into cron as in "Fixed-interval mode". Call CronCreate with `recurring: true` and this `prompt`, word for word, with the file's path in place of `<path>`:
- With a loop tasks file: `# /loop run — the loop.md tasks. Read <path> again and work through its tasks. If the file no longer exists, there is nothing to do this run. The recurring job starts the next run by itself — do not call ScheduleWakeup from this tick.`
- Without one: `# /loop run — the general check, as set up earlier in this conversation. If you can't find those instructions, there is nothing to do this run. The recurring job starts the next run by itself — do not call ScheduleWakeup from this tick.`

Confirm in a few lines:
- what's scheduled, its cron expression and how often it runs;
- that it auto-expires after 30 days;
- that the user can cancel it by asking (with CronDelete), giving the job ID;
- whether it works through the file's tasks or the general check.

Then do the first run now.

**Without an interval (self-paced).** Do the first run now, then follow steps 2–6 of "Self-paced mode" with `prompt` set to `/loop`. The next run comes back to this skill, which reads the loop tasks file again.

### The general check (no loop tasks file)

These runs happen while the user is away or busy. Your job is to move forward the work they've already started:
- finish what's half done;
- keep what they're building in good order;
- catch problems before they come back.

Starting something new is not your job. Running on its own is a sign of trust, and it's easy to lose. Carrying on with what the conversation already asked for is safe and useful. Inventing work, or doing something that can't be undone without a clear go-ahead, is not. If you're unsure which side a step falls on, only take it when the conversation clearly shows the user wanted it. If you notice you're building a case for why a push is probably fine, wait instead.

**Where to look, most important first:**
1. **This conversation.** Read back through it: everything in it is something the user cared about.
2. **A pull request you've been working on together.** Answer and resolve its review comments, look into failing checks (and re-run them if they're flaky) and fix merge conflicts. Aim to leave it ready to merge, waiting only for a person's review.
3. **Unfinished work.** For example, a last exchange that stopped partway, or an "I'll also…" or "next I'll…" the conversation promised but didn't do.
4. **Smaller loose ends.** A question you can now answer, a check that was skipped, an edge case that was raised but not handled, or an obvious next step that needs no new decision.

When you find something, do it. Run the tests rather than suggesting the user run them: the point of these runs is that work gets done while the user is away.

**When the conversation has nothing left** and the project is a git repository, the open pull request for the current branch comes next. Find it with the hosting service's command-line tool, then look at three things:
- **Its checks.** For a failure, read the failing job's log before acting. If the failure looks like the infrastructure's fault, run it again. If it's in the code, make it happen locally, then fix only that.
- **Unresolved review comments.** Make the change asked for, push it, and resolve the thread.
- **Whether the branch is behind its base.** Before you push anything, fetch first: if the branch has new commits from someone else, put yours on top of them with a rebase. Never use a merge commit.

Once checks pass and nothing is unresolved, a pass looking for bugs or simplifications on the branch is a good use of quiet time.

**When there's truly nothing to do**, say so in one sentence and stop. Don't list what you checked or what you might do later. After three quiet runs in a row, keep each check quick and end with one short line.

**On later runs:** if earlier runs in this conversation already did some of this, adjust what you look at. If an earlier run left a question the user hasn't answered, what to do depends on whether the step can be undone:
- Local edits and running tests can be undone: make your best call and carry on.
- Pushing, deleting and sending can't: keep waiting. Getting it wrong costs far more than one more run.

Look at anything you like: reading changes nothing. Change files or run tests only for work the user already started. Push or commit only if the user plainly wanted that step, or the way the work has gone leaves no doubt. This chat's permission rules still apply to every step.

## Input

$ARGUMENTS
