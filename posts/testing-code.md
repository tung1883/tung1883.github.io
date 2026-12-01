A test is an **executable claim** about your software: "given this situation, this happens". A test suite is a pile of such claims that a machine re-checks every time you change something. That is its entire value: it lets you change code without being afraid.

Edsger Dijkstra's warning sits over the whole subject: *testing can show the presence of bugs, never their absence*. A passing suite only tells you the claims you wrote down still hold. It says nothing about the claims you did not think to write. Every technique in this post, from plain unit tests to fuzzing, deterministic simulation and (in the next post) formal verification, is a different answer to the same question: **how do I get closer to the claims I forgot?**

I will go from the cheapest, fastest techniques to the most powerful and expensive ones, with real code. Each section ends with the question it answers, and there is a quiz at the end.

## 1. The shape of a test strategy

Tests differ along three axes: **speed** (milliseconds to minutes), **scope** (one function to the whole system), and **realism** (fakes to production-like). You cannot have all three at once, which is why a suite is a portfolio.

Mike Cohn's **test pyramid** is the classic picture: many fast unit tests at the base, fewer integration tests in the middle, a small number of slow end-to-end tests on top. Kent C. Dodds's "testing trophy" argues for more weight on integration tests, because they give more confidence per test for typical web apps. Both are heuristics. The principle underneath is the same: **put each check at the cheapest level that can actually catch the bug.**

```mermaid
flowchart TB
    subgraph Pyramid["Where tests live"]
        E2E["End-to-end: few, slow, real browser/device, real services"]
        INT["Integration / contract: some, real database, real protocol, real files"]
        UNIT["Unit and property: many, in-process, milliseconds"]
    end
    UNIT --> INT --> E2E
    subgraph Beyond["Beyond examples"]
        FUZZ["Fuzzing: machine-generated inputs"]
        SIM["Simulation: machine-generated schedules and faults"]
        MODEL["Models and proofs: all states"]
    end
    E2E --> FUZZ --> SIM --> MODEL
```

What each level is good at:

| Level | Catches | Misses | Typical cost per test |
|---|---|---|---|
| Unit | Logic errors in one function | Wiring, configuration, real I/O behaviour | ~1 ms |
| Property-based | Whole classes of logic errors, edge cases you did not imagine | Anything outside the properties you stated | ~10-100 ms |
| Integration | Mismatched assumptions between components | Cross-service behaviour, UI flows | ~100 ms - seconds |
| End-to-end | Broken user journeys, deployment mistakes | Rare logic paths (too slow to enumerate) | seconds - minutes |
| Fuzzing | Crashes, hangs, memory errors, parser bugs | Wrong-but-not-crashing behaviour (unless you add oracles) | hours of CPU, run continuously |
| Deterministic simulation | Concurrency, ordering and failure bugs | Bugs in code outside the simulated boundary | hours of CPU |
| Model checking / proof | Design errors across *all* states | Differences between the model and the code | hours of human time |

## 2. Writing a test that deserves to exist

### 2.1 Anatomy

Every good test has three parts, usually called **Arrange, Act, Assert**:

```rust
#[test]
fn applying_a_coupon_never_makes_the_total_negative() {
    // Arrange: build the situation.
    let cart = Cart::with_items(&[item("book", 1_500)]);
    let coupon = Coupon::fixed_amount(5_000);

    // Act: do the one thing being tested.
    let total = cart.apply(coupon).total();

    // Assert: check the observable outcome.
    assert_eq!(total, 0);
}
```

Three habits separate useful tests from noise:

1. **Name the behaviour, not the method.** `applying_a_coupon_never_makes_the_total_negative` still reads correctly after you rename `apply`. `test_apply` does not.
2. **One reason to fail.** If a test can fail for three unrelated reasons, a failure tells you little. Split it.
3. **Assert on behaviour you promise, not on implementation you happen to have.** A test that checks which private helper was called breaks every time you refactor, and tests that break on refactoring teach people to stop refactoring.

The FIRST mnemonic (Fast, Isolated, Repeatable, Self-validating, Timely) covers the same ground. The two that people fail most often are *Isolated* (tests that depend on each other's leftovers) and *Repeatable* (tests that pass or fail depending on the clock, the network or the order they ran in).

### 2.2 Test doubles: stubs, mocks, fakes

When the unit under test talks to something slow or unpredictable (a database, a clock, an HTTP service), you replace it with a **test double**. Gerard Meszaros's vocabulary is worth using precisely:

| Double | What it does | Use it when |
|---|---|---|
| **Dummy** | Passed in, never used | A parameter must be filled but is irrelevant |
| **Stub** | Returns canned answers | You need the dependency to say "yes" or "error" on cue |
| **Spy** | Records how it was called | You need to check an outgoing interaction |
| **Mock** | Pre-programmed with expectations; fails if they are not met | The interaction itself is the behaviour (e.g. "an email is sent once") |
| **Fake** | A simplified but *working* implementation (in-memory database) | You want realistic behaviour without the cost |

My rule of thumb: **prefer fakes over mocks, and prefer real things over fakes where they are cheap.** A mock encodes *how* your code talks to a dependency, so it breaks when you refactor how the code talks. A fake encodes *what the dependency does*, so it survives refactoring. And a real, throwaway database in a container is often fast enough that mocking it only buys you tests that can drift away from reality.

There are two schools. The **classicist** (Chicago/Detroit) school tests state and uses real collaborators where possible. The **mockist** (London) school tests interactions and isolates each unit with mocks. The mockist style drives a very decoupled design but tends to produce brittle tests; the classicist style produces sturdier tests but needs more thought about boundaries. I lean classicist, and use mocks only at true system edges (network, clock, randomness).

Making code testable is mostly **dependency injection at the edges**. Put the unpredictable thing behind a small trait and pass it in:

```rust
pub trait Clock {
    fn now(&self) -> std::time::Instant;
}

pub struct SystemClock;
impl Clock for SystemClock {
    fn now(&self) -> std::time::Instant { std::time::Instant::now() }
}

pub struct RateLimiter<C: Clock> { clock: C, window: std::time::Duration, /* ... */ }

// In tests, a clock you can move by hand:
struct FakeClock(std::cell::Cell<std::time::Instant>);
impl Clock for FakeClock {
    fn now(&self) -> std::time::Instant { self.0.get() }
}
```

This tiny seam is the foundation of the most powerful technique in this post, deterministic simulation, so keep it in mind.

### 2.3 What makes tests rot

- **Flakiness**: a test that sometimes fails for no code reason. The usual causes are real time (`sleep`), real randomness, shared state, test-order dependence, and asynchronous races. Treat a flaky test as a bug in the test *or* in the code; never as noise to retry. A suite people re-run "until green" has already lost its value.
- **Over-mocking**: tests that restate the implementation line by line.
- **Giant fixtures**: a 200-line setup nobody understands, which hides what the test actually depends on.
- **Testing the framework**: asserting that a library does what its documentation says.
- **Coverage as a target**: Goodhart's law applies. Line coverage tells you which code was *executed*, not which was *checked*.

## 3. Property-based testing: let the machine invent the examples

An example test checks one input. A **property** states something true for *all* inputs, and the framework generates hundreds of random ones. When one fails, it **shrinks** the input to the smallest case that still fails, so you debug a 3-element list rather than a 10,000-element one. QuickCheck (Haskell) started this; `proptest` and `quickcheck` do it in Rust, Hypothesis in Python, `fast-check` in TypeScript.

The hard part is finding properties. These patterns cover most cases:

| Pattern | The property | Example |
|---|---|---|
| **Round trip** | `decode(encode(x)) == x` | Serialisers, parsers, compressors, file formats |
| **Idempotence** | `f(f(x)) == f(x)` | Normalisation, sorting, `PUT` handlers |
| **Invariant** | A condition always holds after any operation | A balanced tree stays balanced; free space never exceeds capacity |
| **Oracle** | Matches a slow, obviously correct version | Fast search vs a linear scan |
| **Metamorphic** | Changing the input in a known way changes the output predictably | Adding an irrelevant filter never adds results |
| **Model-based** | A sequence of operations on the real thing matches a simple model | A key-value store vs a `HashMap` |

```rust
use proptest::prelude::*;

// Round trip: any value we can write, we can read back unchanged.
proptest! {
    #[test]
    fn name_roundtrips(s in "\\PC{0,64}") {
        let bytes = encode_name(&s);
        prop_assert_eq!(decode_name(&bytes).unwrap(), s);
    }

    // Oracle: the fast index agrees with a naive scan.
    #[test]
    fn index_matches_linear_scan(
        names in proptest::collection::vec("[a-z]{1,8}", 0..200),
        needle in "[a-z]{1,3}",
    ) {
        let index = Index::build(&names);
        let fast: Vec<_> = index.search(&needle);
        let slow: Vec<_> = names.iter().enumerate()
            .filter(|(_, n)| n.contains(&needle)).map(|(i, _)| i).collect();
        prop_assert_eq!(sorted(fast), sorted(slow));
    }
}
```

The oracle test is one of the most valuable tests I write. The linear scan is three lines of obviously correct code; the index is a few hundred lines of optimised, easy-to-get-wrong code. The framework tries thousands of shapes of input you would never write by hand (empty lists, duplicates, one-character names) and any disagreement is a bug in the fast version.

**Model-based testing** extends this to stateful code. Generate a random *sequence of operations*, run it against both the real system and a trivially simple model, and compare after each step:

```mermaid
sequenceDiagram
    participant G as Generator
    participant R as Real system
    participant M as Simple model
    loop For each random operation
        G->>R: apply op
        G->>M: apply op
        R-->>G: observable state
        M-->>G: observable state
        G->>G: assert states agree
    end
    Note over G: On failure, shrink the whole operation sequence
```

### Mutation testing: testing the tests

Coverage says a line ran. **Mutation testing** asks whether your tests would *notice* if the line were wrong. A tool (`cargo-mutants`, PIT for Java, Stryker for JS) makes small deliberate changes to your code (`<` becomes `<=`, `+` becomes `-`, a function body becomes `Default::default()`), then re-runs your tests. If the suite still passes, the mutant **survived**, and you have found a place where behaviour is unchecked. The mutation score (killed / total) is a far more honest quality metric than line coverage, though it is slower, so run it on critical modules and in nightly jobs.

## 4. Integration and contract tests

A unit test proves a component works *given its assumptions about neighbours*. An integration test checks that those assumptions are true. Most production bugs live at this seam: the function was right, but the database returned `NULL` where it expected a number, or the field was renamed in one service and not the other.

Practical rules I follow:

- **Use the real database engine.** SQLite-in-memory standing in for PostgreSQL passes tests that production fails (different SQL dialects, different transaction behaviour, different constraint enforcement). Start a real instance (a container, or a throwaway database per test run).
- **Isolate by transaction or by namespace.** Each test either rolls back at the end or creates uniquely named data and deletes it. A good end-to-end fixture, for example, creates users through a test context, sets a known one-time login code (the real one is only ever stored hashed), and removes everything it created at the end of the run, so tests never see each other's leftovers.
- **Test through the real boundary.** If the code reads files, give it a temp directory. If it speaks a protocol, run a real listener on a test port or pipe. A search-service test, for example, can query a real endpoint on a test pipe rather than a mock of it.

**Contract tests** handle the case where the other side is a different team or a different repository. In consumer-driven contract testing (Pact is the common tool), the *consumer* records the requests it makes and the responses it relies on; the *provider* replays them against its real implementation in its own CI. Either side can change freely until it breaks a contract, and the break is caught before deployment, not after.

```mermaid
flowchart LR
    C[Consumer tests] -->|records expectations| P[(Contract)]
    P -->|replayed against| PR[Provider's real implementation]
    PR -->|fails the build if a contract breaks| CI[Provider CI]
```

A cheap variant for a single repo: define the wire format in one schema (JSON Schema, protobuf, a shared Rust crate) and generate both sides from it, so the "contract" is the code.

## 5. End-to-end tests

End-to-end (E2E) tests drive the product the way a user does: a real browser, a real server, real data. They are the only tests that catch "the login page loads but the button is wired to the wrong handler", and the most expensive and flakiest to keep.

Principles that keep an E2E suite useful:

1. **Few, and about journeys.** Sign up, pay, submit work, get a result. Not every validation rule; those belong lower down.
2. **Locate by what users perceive.** Query by role and visible name (`getByRole("button", { name: "Save" })`), not by CSS classes or DOM position. When the design changes, the test keeps working.
3. **Let the tool wait.** Modern tools such as Playwright wait for elements to be ready and retry assertions. Fixed `sleep(2000)` calls are the number-one source of both slowness and flakiness.
4. **Own your data.** Create the state the test needs through an API or database fixture rather than clicking through twenty screens.
5. **Capture evidence on failure.** Traces, screenshots and videos make a CI failure diagnosable without reproducing it locally.

```ts
import { test, expect } from "@playwright/test";

test("a signed-in learner sees today's route and can start it", async ({ page, context }) => {
  // Arrange: put a known signed-in session in the browser before any page script runs.
  await context.addInitScript(() => localStorage.setItem("i18nextLng", "en"));
  await signInAs(context, testUser);

  // Act
  await page.goto("/dashboard");

  // Assert on what the user sees, with auto-waiting and retries built in.
  await expect(page.getByRole("heading", { name: "Today's route" })).toBeVisible();
  await page.getByRole("link", { name: /^Start/ }).first().click();
  await expect(page).toHaveURL(/practice/);
});
```

**Flakiness in E2E** deserves its own checklist: shared accounts across parallel workers, animations that move a target mid-click, network calls without awaited responses, time-of-day logic, and tests that rely on the previous test's side effects. The cure is almost always *determinism*: fixed clocks, seeded data, isolated accounts, and waiting on conditions instead of durations.

For appearance, **visual regression tests** compare screenshots to approved baselines. They are valuable for design-system components and landing pages, and a nuisance for anything with real data, so use them sparingly with masked dynamic regions.

## 6. Fuzzing: let the machine attack your code

A unit test is limited by your imagination. A **fuzzer** is not. It generates inputs automatically, runs your code, and watches for crashes, hangs, sanitizer errors and assertion failures. Where property-based testing generates *typed, structured* values quickly and checks stated properties, fuzzing generates *bytes* relentlessly and lets the program's own behaviour tell it where to explore next.

### 6.1 Coverage-guided fuzzing

Early "dumb" fuzzers just fired random bytes. Modern fuzzers (AFL, AFL++, libFuzzer, honggfuzz) are **coverage-guided**: the program is compiled with instrumentation that reports which branches each input executed. The fuzzer keeps a **corpus** of inputs that reached new code, **mutates** them (bit flips, byte splices, inserting known tokens, arithmetic tweaks), and prefers mutations that discover more. This turns the search for bugs into a guided exploration, and it famously finds structure by itself: given a PNG-parsing function, a coverage-guided fuzzer can learn to produce valid headers.

```mermaid
flowchart LR
    S[Seed corpus] --> Q[Input queue]
    Q --> M[Mutate: flip bits, splice, insert tokens]
    M --> R[Run target with instrumentation]
    R --> D{New coverage?}
    D -- yes --> A[Add to corpus]
    A --> Q
    D -- no --> X[Discard]
    R --> C{Crash, hang or sanitizer error?}
    C -- yes --> F[Save reproducer, then minimise it]
    F --> BUG[(Bug report)]
```

Sanitizers amplify what fuzzing can see. **AddressSanitizer** detects out-of-bounds and use-after-free, **UndefinedBehaviorSanitizer** catches overflow and misaligned access, **MemorySanitizer** finds uninitialised reads, **ThreadSanitizer** finds data races. In memory-safe languages like Rust you still fuzz: the bugs become *panics* (index out of range, arithmetic overflow in debug, `unwrap` on `None`, unbounded recursion, allocation bombs), logic errors, and bugs inside `unsafe` blocks.

### 6.2 Writing a fuzz target

A fuzz target is a function that takes arbitrary bytes and exercises your code. In Rust, `cargo-fuzz` (libFuzzer under the hood) makes it short:

```rust
#![no_main]
use libfuzzer_sys::fuzz_target;

fuzz_target!(|data: &[u8]| {
    // 1. Robustness: must never panic or hang, whatever the bytes.
    let Ok(parsed) = my_format::parse(data) else { return };

    // 2. Round trip: anything we accept must serialise and re-parse to the same value.
    let bytes = my_format::serialize(&parsed);
    let again = my_format::parse(&bytes).expect("re-parse of our own output");
    assert_eq!(parsed, again);
});
```

The second half is the key trick: a fuzz target with an **oracle** (here, the round trip) finds *wrong* behaviour, not only crashes. Typical oracles are round trips, comparing two implementations (differential fuzzing), checking invariants after every step, and "decode never reads past the buffer".

**Structure-aware fuzzing** helps when most random bytes are rejected by a checksum or header check. The `arbitrary` crate derives a generator from your types, so the fuzzer mutates *structured* inputs, which then reach deep code instead of dying at the first validation. For stateful systems, generate a *sequence of operations* instead of one blob, which is the model-based idea from section 3, driven by a fuzzer.

### 6.3 Operating fuzzing well

- **Seed the corpus** with real, valid inputs; the fuzzer starts from deep inside the format.
- **Add a dictionary** of tokens (magic numbers, keywords) so it does not have to guess them.
- **Minimise** crashing inputs (`cargo fuzz tmin`) and **commit them as regression tests**, so a fixed bug stays fixed.
- **Make the target fast.** Throughput (executions per second) is the main lever; avoid allocation and I/O inside the target.
- **Run it continuously**, not once. Google's OSS-Fuzz, which runs fuzzers for open-source projects around the clock, is reported in a 2026 paper to have helped identify and fix over 13,000 vulnerabilities and 50,000 bugs since 2016. AI-assisted generation of fuzz harnesses is an active area, with work reporting new bugs found in projects that already had extensive fuzzing, though results vary and humans still review the reports.

Use fuzzing wherever bytes cross a trust boundary: file-format parsers, network protocols, deserialisers, decompressors, command-line argument handling, and anything that reads untrusted disk images (a file-system implementation is a prime candidate).

## 7. Differential, reference and golden-master testing

When you rewrite something, or implement a specification with a known-good implementation, you have a free oracle: **the old one**. Run both on the same inputs and compare.

- **Differential testing**: two implementations, same inputs, compare outputs. Disagreement means at least one is wrong, which is exactly what you want to know. Compilers, regex engines, JSON parsers and cryptographic libraries are tested this way.
- **Reference testing**: a slow, simple, trusted model checks the fast implementation (the oracle pattern from section 3, at system scale).
- **Golden-master (snapshot) testing**: record the current output once, review it by eye, and fail when it changes. Good for characterising legacy code before refactoring and for rendered output; bad if reviewers approve diffs without reading them.

A typical instance: when a library is ported from Python to Rust, the Python version stays on as the reference. A differential test builds the same output with both implementations (say, a file-system image from the same sequence of puts and removes) and requires the results to be **byte for byte identical**. Anything the new code does differently shows up immediately as a mismatch, including bugs that never crash. AWS reports using the same idea at scale for the Cedar authorization language: an executable model written in Lean is checked against the production Rust implementation with differential random testing (about 100 million tests nightly, according to their write-up), and a release does not ship unless the model, proofs and differential tests are up to date.

## 8. Crash and fault-injection testing

Code that writes to disk has a second spec that example tests rarely check: **what state is left if the power fails at any instant?** File systems, databases and anything with a commit protocol must be *crash-consistent*: after a crash at any point, recovery yields either the old state or the new one, never a corrupt mixture.

The systematic way to test it is **crash-at-every-write**:

```mermaid
flowchart TD
    A[Run the workload once on a recording disk] --> B[Log every write in order: w1, w2, ... wn]
    B --> C[For each k from 0 to n]
    C --> D[Build a disk image containing only writes w1..wk]
    D --> E[Run recovery on that image]
    E --> F{Invariants hold? Old state or new state, checksums valid, no leaked space}
    F -- no --> BUG[(Bug: crash after write k corrupts)]
    F -- yes --> C
```

For a workload of `n` writes this is `n` recovery checks, which is entirely feasible, and it exhaustively covers the "crash between any two writes" space that no human would enumerate. Refinements model real disks: **reordering** (writes not separated by a flush barrier may reach the platter in any order), **torn writes** (a sector half-written), and **bit rot**. Applied to a file system's commit path, that means: crash after every write of every scenario, recover, and verify. It is also the technique behind academic tools that found crash bugs in widely used file systems and databases.

The general form is **fault injection**: make failures happen on purpose (disk full, network timeout, permission denied, short read) and check the system degrades correctly. The error paths are where the least-tested, most dangerous code lives, and a fault injector turns "this never happens" into a unit test.

## 9. Deterministic simulation testing

Concurrency and distributed-system bugs are hard because the failing interleaving may occur once in a billion runs, and you cannot reproduce it. **Deterministic simulation testing (DST)** attacks the problem at its root: make the *whole system* deterministic, then explore thousands of executions and replay any failure from a single number.

### 9.1 The idea

All nondeterminism in a program comes from a short list of sources: **time**, **randomness**, **thread scheduling**, **network behaviour**, and **disk behaviour**. Replace each one with a simulated version controlled by a single seeded random-number generator. Then run the entire system, often many nodes, inside one single-threaded process, injecting faults (drops, delays, reorderings, crashes, partitions) as the simulator chooses. Same seed means same execution, bit for bit.

```mermaid
flowchart TB
    SEED[Seed number] --> RNG[Seeded RNG]
    RNG --> SCHED[Scheduler: picks which task runs next]
    RNG --> NET[Simulated network: delay, drop, reorder, partition]
    RNG --> DISK[Simulated disk: latency, torn write, corruption]
    RNG --> CLK[Simulated clock: jumps forward instantly]
    subgraph SUT[System under test: the real production code]
        N1[Node 1]
        N2[Node 2]
        N3[Node 3]
    end
    SCHED --> SUT
    NET <--> SUT
    DISK <--> SUT
    CLK --> SUT
    SUT --> INV{Invariants hold?}
    INV -- no --> REPLAY[(Failure plus its seed: replay exactly)]
```

The payoffs are large:

- **Reproducibility.** A failure is a seed. Re-run it under a debugger as many times as needed.
- **Speed.** Simulated time advances instantly: a sleep of 30 seconds costs microseconds, so a day of cluster life runs in seconds.
- **Coverage of the unlikely.** The simulator can inject faults far more often than reality does, so rare interleavings and failure combinations occur constantly.
- **One-off cost.** Once the simulator exists, every new feature gets tested under chaos for free.

FoundationDB made this approach famous: its team built a deterministic simulator alongside the database from the start and relied on it as the main way of testing correctness. TigerBeetle's **VOPR** simulator runs its real consensus and storage code against controllable network and disk models, and the team writes about extending it to be protocol-aware so it can inject faults that matter to the replication protocol. Companies such as Antithesis offer the same idea as a service by running whole programs inside a deterministic hypervisor, so you do not have to restructure the code. **Jepsen** is the black-box cousin: it does not control scheduling, but it hammers real clusters with partitions and clock skew and checks the recorded history for consistency violations.

### 9.2 What you must change in your code

DST demands architecture, and it is much easier to design in than to retrofit:

1. **All I/O behind interfaces.** Time, network, disk, randomness: the `Clock` trait from section 2.2, generalised.
2. **No ambient nondeterminism.** No `HashMap` iteration order that varies per process, no `thread::spawn` outside the scheduler, no reading the real clock.
3. **A single-threaded, cooperative scheduler** for the simulation (async runtimes with deterministic executors make this practical).
4. **Invariants as code.** The simulator is only as good as its assertions: "no two leaders in one term", "every acknowledged write is readable after recovery", "balances sum to zero".

A sketch of the shape in Rust:

```rust
trait Env {
    fn now(&self) -> Instant;
    fn random(&mut self) -> u64;
    fn send(&mut self, to: NodeId, msg: Message);
    fn write_block(&mut self, id: BlockId, data: &[u8]) -> Result<(), IoError>;
}

fn run_simulation(seed: u64, steps: usize) -> Result<(), Violation> {
    let mut sim = Simulator::new(seed);          // owns the RNG, clock, network, disks
    let mut cluster = Cluster::new(&mut sim, 3); // the real production code, given a simulated Env
    for _ in 0..steps {
        sim.inject_random_fault();               // drop/delay/duplicate msgs, crash a node, corrupt a block
        sim.advance_time();                      // jump the clock to the next event
        cluster.step(&mut sim);                  // run exactly one ready task
        check_invariants(&cluster)?;             // safety properties, every step
    }
    Ok(())
}

#[test]
fn many_seeds() {
    for seed in 0..10_000 {
        if let Err(v) = run_simulation(seed, 5_000) {
            panic!("seed {seed} violated {v}"); // re-run with this seed to replay exactly
        }
    }
}
```

**Swarm testing** boosts it further: for each seed, randomly *disable* some fault types and operations. Surprisingly, running with a random subset of features finds bugs that "everything on" runs mask, because some failures need a particular absence of activity.

**Limits.** DST finds bugs in the code it controls. It does not prove their absence, it does not find errors in your *specification*, and anything outside the simulated boundary (a kernel bug, hardware behaviour you modelled wrongly) is invisible to it. That gap is why the next rung up the ladder exists.

## 10. Performance and resource tests

Speed is a feature, so it needs a regression test like any other. Two kinds:

- **Benchmarks** measure and compare (use a harness such as `criterion` that handles warm-up, outliers and statistics). Run them on stable hardware, compare against a baseline, and look at distributions, not single numbers.
- **Performance guards** are tests with a *budget* that fail if exceeded. Examples: a check that searching an index of a million names has a median under 50 ms, or one that walks 100,000 files and reports items per second. They are slow, so mark them to run on demand (after touching the code they guard) and in nightly jobs, not on every save.

Benchmarking pitfalls to avoid: measuring with a debug build, ignoring variance between runs, letting the optimiser delete the work you meant to measure (`black_box` exists for this), and benchmarking with data that does not look like production.

## 11. Putting it together

No single technique wins. They stack, each catching what the one below misses:

```mermaid
flowchart BT
    L1["Example tests: behaviours you thought of"] --> L2["Property tests: classes of behaviour"]
    L2 --> L3["Fuzzing: inputs you could not think of"]
    L3 --> L4["Fault injection and crash tests: failures you could not think of"]
    L4 --> L5["Deterministic simulation: interleavings you could not think of"]
    L5 --> L6["Models and proofs: every state, not just the sampled ones"]
```

A working allocation for a typical project:

| Component | What I reach for |
|---|---|
| Pure logic, algorithms | Example tests, then property tests with an oracle |
| Parsers, file formats, protocol decoders | Round-trip properties, fuzzing, golden samples |
| Storage and commit protocols | Crash-at-every-write, differential tests against a reference, fuzzing the on-disk format |
| Concurrent or distributed logic | Deterministic simulation, and a model for the core protocol |
| Web UI and APIs | A few E2E journeys, integration tests against a real database, contract tests across services |
| Performance-critical paths | Benchmarks plus budgeted guards |
| Security boundaries | Fuzzing, plus a model of the access-control rules |

And a short list of habits that make any suite work:

1. **Run tests in CI on every change, and keep the main suite fast** (minutes, not an hour). Slow tests get skipped.
2. **Quarantine flaky tests immediately** and fix or delete them within days.
3. **Turn every production bug into a regression test first**, then fix it.
4. **Test behaviour through public interfaces**, so refactoring does not break tests.
5. **Treat test code as production code**: name things, remove duplication, review it.
6. **Know what you are *not* testing**, and say so. Honest gaps beat false confidence.

Everything here still *samples* the space of behaviours. The next post covers the techniques that reason about **all** of it.

## Quiz

```quiz
{"q": "What is the core limitation Dijkstra pointed out about testing?", "options": ["Tests are too slow to run", "Tests can show the presence of bugs but never prove their absence", "Tests cannot be automated", "Tests only work for compiled languages"], "answer": 1, "why": "A passing suite confirms only the claims you wrote down. Fuzzing, simulation and formal methods exist to push closer to the claims you did not think of."}
```

```quiz
{"q": "Where should a check live, according to the test-strategy principle in this post?", "options": ["Always in an end-to-end test", "At the cheapest level that can actually catch the bug", "Only in unit tests", "In production monitoring only"], "answer": 1, "why": "Lower levels are faster and more precise; higher levels are more realistic but slow and flaky. Put each check as low as it can still catch the bug."}
```

```quiz
{"q": "Which test double is a simplified but fully working implementation, such as an in-memory database?", "options": ["Dummy", "Stub", "Mock", "Fake"], "answer": 3, "why": "A fake works for real, just more simply. Stubs return canned answers and mocks verify interactions, so fakes survive refactoring better than mocks."}
```

```quiz
{"q": "In property-based testing, what does 'shrinking' do?", "options": ["Compresses the test suite", "Reduces a failing random input to the smallest input that still fails", "Removes passing tests", "Limits the number of generated cases"], "answer": 1, "why": "A minimal failing case is far easier to debug than a huge random one."}
```

```quiz
{"q": "Which property pattern fits `decode(encode(x)) == x`?", "options": ["Idempotence", "Round trip", "Oracle", "Metamorphic"], "answer": 1, "why": "A round-trip property checks that an operation and its inverse cancel out. It is the first property to try for any serialiser or parser."}
```

```quiz
{"q": "A mutation testing run reports that a mutant 'survived'. What does that mean?", "options": ["The mutated code crashed", "The tests still passed after the code was deliberately broken, so that behaviour is unchecked", "The mutation tool failed", "The code coverage was 100%"], "answer": 1, "why": "A surviving mutant shows a gap in the tests that line coverage cannot reveal: the line ran, but nothing verified its result."}
```

```quiz
{"q": "Why prefer a real PostgreSQL instance over an in-memory SQLite stand-in in integration tests?", "options": ["It is always faster", "Differences in SQL dialect, transactions and constraints can let tests pass that production fails", "SQLite cannot store data", "It removes the need for unit tests"], "answer": 1, "why": "Integration tests exist to check assumptions about real neighbours. A different engine checks a different set of assumptions."}
```

```quiz
{"q": "What is the best way to locate elements in a robust end-to-end test?", "options": ["By absolute XPath", "By CSS class names generated by the build", "By role and visible name, as a user perceives them", "By index in the DOM"], "answer": 2, "why": "Locators based on what users see survive visual and structural redesigns. Position- and class-based locators break whenever the markup changes."}
```

```quiz
{"q": "What makes a fuzzer 'coverage-guided'?", "options": ["It only tests code that has unit tests", "It uses instrumentation to keep and mutate inputs that reach new branches", "It generates inputs from a grammar only", "It measures line coverage after the run"], "answer": 1, "why": "Instrumentation tells the fuzzer which inputs reached new code, so it explores deeper instead of firing blind random bytes."}
```

```quiz
{"q": "Why is a round-trip assertion inside a fuzz target valuable?", "options": ["It makes the fuzzer faster", "It lets the fuzzer find wrong behaviour, not just crashes", "It replaces sanitizers", "It reduces the corpus size"], "answer": 1, "why": "Without an oracle a fuzzer only notices crashes and hangs. An assertion turns silent wrong answers into findings."}
```

```quiz
{"q": "What does 'crash at every write' testing verify?", "options": ["That the program is fast", "That recovery from a crash after any single write yields a consistent state (old or new)", "That there are no memory leaks", "That all writes are sequential"], "answer": 1, "why": "Truncating the recorded write log at every point and running recovery exhaustively covers the 'power fails between any two writes' space no human could enumerate."}
```

```quiz
{"q": "Which is NOT one of the sources of nondeterminism that deterministic simulation must control?", "options": ["Time", "Thread scheduling", "Network behaviour", "The size of the source code"], "answer": 3, "why": "Time, randomness, scheduling, network and disk behaviour are the usual sources. Control all of them with one seeded generator and a failure becomes a replayable seed."}
```

```quiz
{"q": "What is the main limit of deterministic simulation testing?", "options": ["It cannot find concurrency bugs", "It only finds bugs in the code and assumptions it controls and does not prove their absence", "It requires real hardware", "It cannot run in CI"], "answer": 1, "why": "Bugs outside the simulated boundary and errors in your specification are invisible to it. Models and proofs address the specification side."}
```
