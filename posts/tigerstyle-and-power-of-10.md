<blockquote class="epi">“One way is to make it so simple that there are obviously no deficiencies.”<cite>C.A.R. Hoare, <em>The Emperor’s Old Clothes</em>, 1980</cite></blockquote>

Two rulebooks come up whenever people talk about code that does not fall over. Gerard Holzmann's **Power of 10** is ten rules for safety-critical C, written in 2006 at NASA's Jet Propulsion Laboratory. **TigerStyle** is the style guide of TigerBeetle, a financial transactions database written in Zig.

In this post I go through both, then take an ordinary piece of C, apply their ideas one step at a time and measure each step. Some of the results are not what the slogans suggest.

## NASA's Power of 10

The rules are written so that a tool or a reviewer can check them. The "why" column is my own short version.

| # | Rule | Why it matters |
|---|---|---|
| 1 | Simple control flow: no `goto`, no `setjmp`, no recursion | Every path can be followed; stack depth is known |
| 2 | Every loop has a fixed upper bound a tool can prove | No endless loops |
| 3 | No dynamic memory allocation after start-up | No leaks, no surprise pauses, no running out halfway |
| 4 | A function fits on one printed page (about 60 lines) | One person can review it whole |
| 5 | At least two assertions per function on average, without side effects | Wrong assumptions are caught where they happen |
| 6 | Declare data in the smallest possible scope | Fewer places can break it |
| 7 | Check every return value; validate parameters | Errors are not silently dropped |
| 8 | Keep the preprocessor to includes and simple macros | What you read is what compiles |
| 9 | At most one level of pointer dereference, no function pointers | Analysis tools can follow the data |
| 10 | All warnings on from day one, static analysis daily, zero warnings | The machine reviews every line |

## TigerStyle

TigerStyle states its priorities as safety, performance and developer experience, in that order. Highlights:

- **Bounds everywhere.** All loops and all queues have a fixed upper bound. No recursion.
- **Assertions.** An average of at least two per function: arguments, results, invariants. Split `assert(a && b)` into two so you know which failed. Assert what must happen *and* what must not.
- **Memory.** All of it allocated at start-up.
- **Size limits.** At most 70 lines per function and 100 columns per line, as hard limits.
- **Batching.** Spread the cost of network, disk, memory and CPU over many items at once.
- **Types and names.** Explicitly sized integers like `u32`; units at the end of names, as in `latency_ms_max`.
- **Discipline.** All errors handled, strictest warnings, almost no dependencies, and "zero technical debt".

The two agree on most of the core. TigerStyle adds an opinion about **speed**: design for it from the start, mostly by batching.

## The experiment: a tiny ledger

The program applies 20 million money transfers between about a million accounts. An account is created with 1,000 units the first time it appears. A transfer happens only if the sender has enough.

### Version 0: ordinary code

Nothing silly here. A chained hash table that grows when it gets full, one `malloc` per account:

```c
static Node *find(Node *n, uint32_t id) {        /* recursive */
    if (n == NULL) return NULL;
    if (n->id == id) return n;
    return find(n->next, id);
}

static Node *account(uint32_t id) {
    size_t b = hash_u32(id) & (bucket_count - 1);
    Node *n = find(buckets[b], id);
    if (n) return n;
    if (used * 4 > bucket_count * 3) { grow(); b = hash_u32(id) & (bucket_count - 1); }
    n = malloc(sizeof *n);                       /* result not checked */
    n->id = id; n->balance = OPENING; n->next = buckets[b]; buckets[b] = n; used++;
    return n;
}
```

It works and it is readable. What the rulebooks would flag:

- `malloc` and `calloc` are never checked. Out of memory means a crash.
- `grow()` rebuilds the whole table in the middle of a request.
- Memory has no limit. Enough new account ids will take all of it.
- Recursion. (The compiler may turn this one into a loop, but the rule does not depend on luck.)

### Version 1: bounded and preallocated

All memory is reserved at start-up. Loops have a bound. "Full" is an answer, not a crash. Assertions state what must be true.

```c
static uint32_t heads[BUCKETS];
static Node pool[ACCOUNTS_MAX + 1];       /* node 0 means "no node" */

static uint32_t account(uint32_t id) {
    uint32_t b = hash_u32(id) & (BUCKETS - 1);
    uint32_t n = heads[b];
    for (uint32_t step = 0; n != NONE; step++) {
        assert(step < ACCOUNTS_MAX);      /* a cycle would be a bug */
        assert(n <= used);
        if (pool[n].id == id) return n;
        n = pool[n].next;
    }
    if (used == ACCOUNTS_MAX) return NONE;   /* the caller must handle it */
    n = ++used;
    pool[n].id = id; pool[n].balance = OPENING; pool[n].next = heads[b]; heads[b] = n;
    return n;
}
```

And in the transfer itself, an assertion about meaning, not mechanics:

```c
uint64_t before = pool[a].balance + pool[b].balance;
pool[a].balance -= t[i].amount;
pool[b].balance += t[i].amount;
assert(pool[a].balance + pool[b].balance == before);   /* money is neither made nor lost */
```

### Version 2: batching

Transfers already arrive in batches of 8,192. Instead of waiting for memory one account at a time, ask for everything the batch needs first, then do the work:

```c
for (uint32_t i = 0; i < count; i++) {
    __builtin_prefetch(&heads[hash_u32(t[i].from) & (BUCKETS - 1)]);
    __builtin_prefetch(&heads[hash_u32(t[i].to) & (BUCKETS - 1)]);
}
```

(A second loop does the same for the first node of each chain.)

### Version 3: a data layout that suits the machine

Chains mean following pointers around memory. A flat table keeps each account in an array slot of 16 bytes, so four fit in a cache line and a collision usually costs nothing extra:

```c
typedef struct { uint32_t key; uint32_t pad; uint64_t balance; } Slot;  /* key 0 = empty */
static Slot table[SLOTS];                /* twice as many slots as accounts */
_Static_assert(sizeof(Slot) == 16, "four slots per cache line");

for (uint32_t probe = 0; probe < SLOTS; probe++) {      /* bounded, as before */
    Slot *s = &table[(at + probe) & (SLOTS - 1)];
    if (s->key == id + 1) return s;
    if (s->key == 0) { /* claim it, unless the ledger is full */ }
}
```

## Results

| Version | Million transfers/s | Typical batch | Slow batch (p99) | Worst batch | Start-up |
|---|---|---|---|---|---|
| 0. Ordinary | 8.8 | 0.85 ms | 1.81 ms | **27.3 ms** | 0 ms |
| 1. Bounded + preallocated | 8.3 | 0.92 ms | 1.58 ms | 3.0 ms | 13 ms |
| 2. + batched prefetch | 11.6 | 0.65 ms | 1.23 ms | 2.2 ms | 14 ms |
| 3. + flat table | **19.9** | 0.39 ms | 0.73 ms | **1.3 ms** | 20 ms |

<figure class="vchart"><svg class="vc" viewBox="0 0 700 200" width="100%" role="img" aria-label="Throughput of each version"><style>.vc text{font-family:'IBM Plex Mono',ui-monospace,monospace;font-size:13px;fill:var(--ink,#101521)}.vc .muted{fill:var(--ink2,#5d6473);font-size:12px}.vc .num{fill:var(--blue,#1f3d9e);font-weight:600}.vc .grow{transform-box:fill-box;transform-origin:left center;animation:vcgrow 1s cubic-bezier(.2,.7,.2,1) both}.vc .fade{animation:vcfade .6s .7s both}@keyframes vcgrow{from{transform:scaleX(0)}}@keyframes vcfade{from{opacity:0}}@media(prefers-reduced-motion:reduce){.vc .grow,.vc .fade{animation:none}}</style><defs><pattern id="thr" patternUnits="userSpaceOnUse" width="6" height="6" patternTransform="rotate(45)"><line x1="0" y1="0" x2="0" y2="6" style="stroke:var(--blue,#1f3d9e);stroke-width:1.4"/></pattern></defs><line x1="190" y1="4" x2="190" y2="172" style="stroke:var(--ink,#101521);stroke-width:1.2"/><text x="178" y="29" text-anchor="end">0 ordinary</text><rect class="grow" style="animation-delay:0.00s;fill:url(#thr);stroke:var(--blue,#1f3d9e);stroke-width:1.2" x="190" y="12" width="185.7" height="24"/><text class="num fade" x="385.7" y="29">8.8</text><text x="178" y="69" text-anchor="end">1 bounded</text><rect class="grow" style="animation-delay:0.12s;fill:url(#thr);stroke:var(--blue,#1f3d9e);stroke-width:1.2" x="190" y="52" width="175.2" height="24"/><text class="num fade" x="375.2" y="69">8.3</text><text x="178" y="109" text-anchor="end">2 batched</text><rect class="grow" style="animation-delay:0.24s;fill:url(#thr);stroke:var(--blue,#1f3d9e);stroke-width:1.2" x="190" y="92" width="244.8" height="24"/><text class="num fade" x="444.8" y="109">11.6</text><text x="178" y="149" text-anchor="end">3 flat table</text><rect class="grow" style="animation-delay:0.36s;fill:var(--blue,#1f3d9e);stroke:var(--blue,#1f3d9e);stroke-width:1.2" x="190" y="132" width="420.0" height="24"/><text class="num fade" x="620.0" y="149">19.9</text><text class="muted" x="190" y="190">million transfers per second</text></svg><figcaption>Throughput: higher is better</figcaption></figure>

<figure class="vchart"><svg class="vc" viewBox="0 0 700 200" width="100%" role="img" aria-label="Slowest batch of each version"><style>.vc text{font-family:'IBM Plex Mono',ui-monospace,monospace;font-size:13px;fill:var(--ink,#101521)}.vc .muted{fill:var(--ink2,#5d6473);font-size:12px}.vc .num{fill:var(--blue,#1f3d9e);font-weight:600}.vc .grow{transform-box:fill-box;transform-origin:left center;animation:vcgrow 1s cubic-bezier(.2,.7,.2,1) both}.vc .fade{animation:vcfade .6s .7s both}@keyframes vcgrow{from{transform:scaleX(0)}}@keyframes vcfade{from{opacity:0}}@media(prefers-reduced-motion:reduce){.vc .grow,.vc .fade{animation:none}}</style><defs><pattern id="tail" patternUnits="userSpaceOnUse" width="6" height="6" patternTransform="rotate(45)"><line x1="0" y1="0" x2="0" y2="6" style="stroke:var(--blue,#1f3d9e);stroke-width:1.4"/></pattern></defs><line x1="190" y1="4" x2="190" y2="172" style="stroke:var(--ink,#101521);stroke-width:1.2"/><text x="178" y="29" text-anchor="end">0 ordinary</text><rect class="grow" style="animation-delay:0.00s;fill:var(--blue,#1f3d9e);stroke:var(--blue,#1f3d9e);stroke-width:1.2" x="190" y="12" width="420.0" height="24"/><text class="num fade" x="620.0" y="29">27.3</text><text x="178" y="69" text-anchor="end">1 bounded</text><rect class="grow" style="animation-delay:0.12s;fill:url(#tail);stroke:var(--blue,#1f3d9e);stroke-width:1.2" x="190" y="52" width="46.2" height="24"/><text class="num fade" x="246.2" y="69">3.0</text><text x="178" y="109" text-anchor="end">2 batched</text><rect class="grow" style="animation-delay:0.24s;fill:url(#tail);stroke:var(--blue,#1f3d9e);stroke-width:1.2" x="190" y="92" width="33.8" height="24"/><text class="num fade" x="233.8" y="109">2.2</text><text x="178" y="149" text-anchor="end">3 flat table</text><rect class="grow" style="animation-delay:0.36s;fill:url(#tail);stroke:var(--blue,#1f3d9e);stroke-width:1.2" x="190" y="132" width="20.0" height="24"/><text class="num fade" x="220.0" y="149">1.3</text><text class="muted" x="190" y="190">milliseconds</text></svg><figcaption>Worst batch: lower is better</figcaption></figure>

All versions produced exactly the same result: 19,989,638 transfers applied, 1,048,576 accounts and a total of 1,048,576,000 units.

## What the numbers say

**Following the safety rules alone did not make it faster.** Version 1 was slightly slower on average than the ordinary code. What it bought was predictability: the worst batch fell from 27 ms to 3 ms, because nothing rebuilds a table or asks the system for memory in the middle of the work.

**The speed came from thinking about data.** Batching added about 40%. The flat table then added another 70%. TigerStyle's advice to design for performance early is where the gain is.

**Assertions are not always free.** The same builds with assertions turned off:

| Build | With assertions | Without |
|---|---|---|
| 1. Bounded chains | 8.3 M/s | 13.2 M/s |
| 3. Flat table | 19.9 M/s | 21.1 M/s |

In the flat table they cost about 6%. In the chained version they cost much more, because two of them sit inside the innermost loop. Both rulebooks still want them left on, and I would: but measure, and think about *where* you put them.

**Strict warnings caught something while I wrote this.** With assertions off, `before` was suddenly an unused variable, and `-Werror` stopped the build. Annoying for ten seconds, which is the whole idea of rule 10.

## What to take home

- Give everything a limit, and decide what happens when it is reached.
- Reserve memory before you need it, if your program allows.
- Assert meaning ("money is conserved"), not only pointers.
- For speed, look at how the data is laid out and whether work can be batched.
- Measure. A rule that is good for safety is not automatically good for speed.

In a web app you will not do all of this, and you should not try. But a maximum on every retry, queue and cache is cheap in any language.

## How it was measured

AMD Ryzen 5 5600H laptop, Windows 10, GCC 12.2 with `-O2 -std=gnu11 -Wall -Wextra -Werror`. Each build ran 9 times in rotating order; the tables show medians. Throughput varied by roughly 15 to 30% between runs, so treat small differences as noise. This is one workload with random accounts: yours will differ. Version 0 also keeps its table a little fuller than the others, since it grows only when three quarters full.

**Sources:** [TIGER_STYLE.md](https://github.com/tigerbeetle/tigerbeetle/blob/main/docs/TIGER_STYLE.md) · [The Power of 10](https://spinroot.com/gerard/pdf/P10.pdf)
