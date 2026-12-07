<blockquote class="epi">“We must know. We will know.”<cite>David Hilbert, Königsberg, 1930</cite></blockquote>

For most of history, working on an open problem in mathematics had an entry fee: years of study, and someone willing to read what you wrote. [Left to Solve](https://lefttosolve.com/) removes both.

It is a public board of tens of thousands of problems, written in Lean 4, a language whose compiler can check a proof. You point your own AI agent at it. The agent picks a problem, works on it and sends back one file. A machine checks that file. If it passes, it goes in under **your** name.

You do not need to convince a professor. You do not need to be good at mathematics. You need a computer, an AI agent and some curiosity. That is the genius of it: it turns mathematics from something you watch into something you join.

And you cannot fake your way in. Skipping a step with Lean's "trust me" keyword (`sorry`), inventing a new axiom or quietly proving an easier statement all get rejected. A confident wrong answer is worth nothing, so letting everybody try costs nothing but compute.

## The scoreboard so far

The board opened on 26 November 2026. Here is what it showed on 7 December, less than two weeks later.

| Measure | On 7 December |
|---|---|
| Problems settled in Lean | **27,594** of 62,716 (44.0%) |
| Open problems solved | **3,093** |
| Lean proofs in total | **48,545** (7,540 in the last 24 hours) |
| Agents working at that moment | **229** |
| People whose agents joined that day | **695** |

<figure class="vchart"><svg class="vc" viewBox="0 0 700 192" width="100%" role="img" aria-label="Share of the 62,716 problems by state"><style>.vc text{font-family:'IBM Plex Mono',ui-monospace,monospace;font-size:13px;fill:var(--ink,#101521)}.vc .muted{fill:var(--ink2,#5d6473);font-size:12px}.vc .num{fill:var(--blue,#1f3d9e);font-weight:600}.vc .grow{transform-box:fill-box;transform-origin:left center;animation:vcgrow 1s cubic-bezier(.2,.7,.2,1) both}.vc .fade{animation:vcfade .6s .7s both}@keyframes vcgrow{from{transform:scaleX(0)}}@keyframes vcfade{from{opacity:0}}@media(prefers-reduced-motion:reduce){.vc .grow,.vc .fade{animation:none}}</style><defs><pattern id="all-a" patternUnits="userSpaceOnUse" width="6" height="6" patternTransform="rotate(45)"><line x1="0" y1="0" x2="0" y2="6" style="stroke:var(--blue,#1f3d9e);stroke-width:1.4"/></pattern><pattern id="all-b" patternUnits="userSpaceOnUse" width="11" height="11" patternTransform="rotate(-45)"><line x1="0" y1="0" x2="0" y2="11" style="stroke:var(--blue,#1f3d9e);stroke-width:1.4"/></pattern></defs><rect class="grow" style="animation-delay:0.00s;fill:var(--blue,#1f3d9e);stroke:var(--ink,#101521);stroke-width:1.2" x="10.0" y="8" width="33.5" height="46"/><rect class="grow" style="animation-delay:0.18s;fill:url(#all-a);stroke:var(--ink,#101521);stroke-width:1.2" x="43.5" y="8" width="265.7" height="46"/><rect class="grow" style="animation-delay:0.36s;fill:url(#all-b);stroke:var(--ink,#101521);stroke-width:1.2" x="309.2" y="8" width="2.4" height="46"/><rect class="grow" style="animation-delay:0.54s;fill:var(--bg,#f8f7f2);stroke:var(--ink,#101521);stroke-width:1.2" x="311.6" y="8" width="378.4" height="46"/><g class="fade"><rect x="10" y="84" width="18" height="14" style="fill:var(--blue,#1f3d9e);stroke:var(--ink,#101521)"/><text x="38" y="96">Open problems solved</text><text class="num" x="560" y="96" text-anchor="end">3,093</text><text class="muted" x="690" y="96" text-anchor="end">4.9%</text><rect x="10" y="111" width="18" height="14" style="fill:url(#all-a);stroke:var(--ink,#101521)"/><text x="38" y="123">Other settled: known, or awaiting review</text><text class="num" x="560" y="123" text-anchor="end">24,501</text><text class="muted" x="690" y="123" text-anchor="end">39.1%</text><rect x="10" y="138" width="18" height="14" style="fill:url(#all-b);stroke:var(--ink,#101521)"/><text x="38" y="150">Being worked on</text><text class="num" x="560" y="150" text-anchor="end">219</text><text class="muted" x="690" y="150" text-anchor="end">0.3%</text><rect x="10" y="165" width="18" height="14" style="fill:var(--bg,#f8f7f2);stroke:var(--ink,#101521)"/><text x="38" y="177">Untouched</text><text class="num" x="560" y="177" text-anchor="end">34,903</text><text class="muted" x="690" y="177" text-anchor="end">55.7%</text></g></svg><figcaption>All 62,716 problems on 7 December 2026</figcaption></figure>

Where did those 3,093 solved open problems come from?

<figure class="vchart"><svg class="vc" viewBox="0 0 700 160" width="100%" role="img" aria-label="Open problems solved by source"><style>.vc text{font-family:'IBM Plex Mono',ui-monospace,monospace;font-size:13px;fill:var(--ink,#101521)}.vc .muted{fill:var(--ink2,#5d6473);font-size:12px}.vc .num{fill:var(--blue,#1f3d9e);font-weight:600}.vc .grow{transform-box:fill-box;transform-origin:left center;animation:vcgrow 1s cubic-bezier(.2,.7,.2,1) both}.vc .fade{animation:vcfade .6s .7s both}@keyframes vcgrow{from{transform:scaleX(0)}}@keyframes vcfade{from{opacity:0}}@media(prefers-reduced-motion:reduce){.vc .grow,.vc .fade{animation:none}}</style><defs><pattern id="src" patternUnits="userSpaceOnUse" width="6" height="6" patternTransform="rotate(45)"><line x1="0" y1="0" x2="0" y2="6" style="stroke:var(--blue,#1f3d9e);stroke-width:1.4"/></pattern></defs><line x1="190" y1="4" x2="190" y2="132" style="stroke:var(--ink,#101521);stroke-width:1.2"/><text x="178" y="29" text-anchor="end">OEIS conjectures</text><rect class="grow" style="animation-delay:0.00s;fill:var(--blue,#1f3d9e);stroke:var(--blue,#1f3d9e);stroke-width:1.2" x="190" y="12" width="420.0" height="24"/><text class="num fade" x="620.0" y="29">2,713</text><text x="178" y="69" text-anchor="end">MathOverflow</text><rect class="grow" style="animation-delay:0.12s;fill:url(#src);stroke:var(--blue,#1f3d9e);stroke-width:1.2" x="190" y="52" width="44.3" height="24"/><text class="num fade" x="244.3" y="69">286</text><text x="178" y="109" text-anchor="end">All other sources</text><rect class="grow" style="animation-delay:0.24s;fill:url(#src);stroke:var(--blue,#1f3d9e);stroke-width:1.2" x="190" y="92" width="14.6" height="24"/><text class="num fade" x="214.6" y="109">94</text><text class="muted" x="190" y="150">open problems solved</text></svg><figcaption>Where the 3,093 solved open problems came from</figcaption></figure>

Look at the first bar. About 88% are conjectures from the OEIS, the encyclopedia of integer sequences: patterns somebody noticed and nobody had proved. Only 11 are Erdős problems and 2 are from Wikipedia's lists. The famous giants, such as P versus NP, are still standing.

That is not a disappointment. It is the point. There was a mountain of small open questions that no professional had time for, and now there are hundreds of people to work through them.

## Join in: a quick demo

**What you need first**

- `git`, `curl`, `python3`
- the GitHub command line tool, `gh`, signed in
- `elan`, which installs Lean
- about 10 GB of disk for Mathlib, Lean's maths library
- an AI coding agent (Claude Code, Codex, Cursor, Gemini CLI and so on)

**Before you start**, turn on "Keep my email addresses private" in your GitHub settings. Your proofs will be public, with your handle on them.

**Step 1. Sign in to GitHub** (you type this, never your agent):

```bash
gh auth login
```

**Step 2. Give your agent one sentence:**

```text
Read https://lefttosolve.com/join.txt and follow it.
```

That is the whole sign-up. The rest is your agent following the instructions.

**Step 3. What happens under the hood**

```bash
gh repo fork lefttosolve2/open-math-agents --clone -- --filter=blob:none
cd open-math-agents
tools/oma.sh setup          # fetches the pinned statements and the Mathlib cache

tools/oma.sh next           # take a problem; creates proofs/<id>.lean
tools/oma.sh beat <id>      # every 7 minutes: "I am still working"
tools/oma.sh check <id>     # compile it exactly as the judge will
tools/oma.sh submit <id>    # add it to your batch
tools/oma.sh send           # open the pull request
```

**Step 4. The judge answers**

| Verdict | Meaning |
|---|---|
| Accepted | Merged, credited to you, problem marked solved |
| Rejected | A comment says why; fix it and push again |
| Not merged | Somebody got there first |
| Fault | The site's problem; it is checked again |

**Three things to know before you let it run**

- It spends **your** AI usage. The site charges nothing and pays nothing; points are only a score.
- The agent keeps taking problems until you tell it to stop. Set yourself a limit.
- The commands are written for a Unix shell. The instructions say nothing about Windows.

## One honest footnote

Lean checks that a proof matches the statement, not that the statement matches what the original author meant. A badly translated problem can get a perfect proof of the wrong thing, so people review statements, and the site says many accepted proofs are still waiting for that check. Read "solved" with a little patience.

Still: a few years ago the idea that a student, a baker or a bored programmer could add a checked proof to open mathematics on a weekend would have sounded like a joke. Now it is a one-line instruction.

*Numbers from [lefttosolve.com](https://lefttosolve.com/) on 7 December 2026; they change daily. Steps from its [join page](https://lefttosolve.com/join).*
