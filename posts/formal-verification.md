Testing, however clever, **samples** behaviour: it runs the program on some inputs and some schedules and tells you those were fine. **Formal verification** takes a different bet. You write down, in a precise mathematical language, what the system is supposed to do, and a tool checks that the claim holds for **all** behaviours the description allows, not just the ones you tried.

That sounds like a research topic, and for decades it mostly was. In the last few years it has moved: major companies verify production code, the Rust standard library is the subject of a community verification effort, proof assistants like Lean have grown large ecosystems, and large language models have made writing proofs plausible for the first time. This post explains what formal verification is, how each major technique works (with runnable examples), a worked model you can run yourself, where the field stands as of late 2026, what AI changes, and the honest limits.

A note on sources: the state-of-the-art sections draw on papers and posts published in 2025-2026. Preprints, company blogs and benchmark numbers move quickly, so I link each claim and mark which ones are the authors' own results rather than independent confirmation.

## 1. What formal verification actually is

Three words carry the whole idea.

- **Specification**: a precise, machine-readable statement of what must be true. "The balance never goes negative." "Two nodes are never both leader in the same term." "This function returns the largest element."
- **System** (or **model**): the thing being checked, either the real code or an abstraction of it.
- **Verification**: a tool, or a proof you construct and a tool checks, that the system satisfies the specification in every possible execution.

```mermaid
flowchart LR
    SPEC[Specification: what must hold] --> CHECK{Checker}
    SYS[System or model: what it does] --> CHECK
    CHECK -- all behaviours satisfy it --> OK[Verified]
    CHECK -- some behaviour violates it --> CE[Counterexample: a concrete failing execution]
```

The counterexample is half the value. A model checker does not just say "no"; it hands you the exact sequence of steps that breaks the property, which is often the first time anyone realises the bug is possible.

### The assurance ladder

Formal methods are not one thing. They are a ladder, and each rung trades effort for strength:

```mermaid
flowchart BT
    A["Types: wrong programs do not compile"] --> B["Tests: sampled behaviours"]
    B --> C["Property-based tests and fuzzing: generated behaviours"]
    C --> D["Bounded model checking: all behaviours up to a size bound"]
    D --> E["Model checking of a design: all states of a model"]
    E --> F["Auto-active verification (SMT): proofs of code, mostly automatic"]
    F --> G["Interactive proof: machine-checked proofs, full human guidance"]
```

You do not have to climb to the top. Most real value comes from picking the *lowest rung that rules out the bug you fear*, and using the higher rungs only for the small core where a mistake is catastrophic: consensus protocols, memory allocators, cryptography, authorisation rules, file-system commit paths.

### Vocabulary you need

| Term | Meaning |
|---|---|
| **Safety property** | "Nothing bad ever happens": an invariant over states. Violations have a finite counterexample |
| **Liveness property** | "Something good eventually happens": progress, termination. Needs fairness assumptions to be meaningful |
| **Invariant** | A condition true in every reachable state |
| **State space** | The set of all states a system can reach. Model checking explores it; *state explosion* is its enemy |
| **Soundness** | If the tool says "verified", the property really holds (given the tool is correct) |
| **Trusted computing base (TCB)** | The parts you must believe without proof: the checker, the compiler, the spec itself, the hardware |
| **Refinement** | Showing a detailed implementation behaves like a simpler specification |
| **Verification vs validation** | Verification: "did we build it right (to the spec)?" Validation: "did we write the right spec?" |

That last distinction is the most important in the whole subject, and the limits section returns to it.

## 2. Technique 1: model checking

A **model checker** takes a description of a system as a state machine (variables, an initial state, and the steps that may happen), plus properties, and explores **every reachable state**. If a state violates an invariant, it prints the path to it.

```mermaid
stateDiagram-v2
    [*] --> S0
    S0 --> S1: action a
    S0 --> S2: action b
    S1 --> S3: action b
    S2 --> S3: action a
    S3 --> BAD: action c
    BAD: invariant violated
    note right of BAD
        Model checker reports the path
        S0, S1, S3, BAD as the counterexample
    end note
```

Why this is powerful for *concurrent and distributed* designs: these are exactly the systems where bugs hide in rare **interleavings** (step A of process 1, then step B of process 2, then step C of process 1 again, with a crash between). Tests cannot enumerate those. A model checker does.

The main tools:

- **TLA+** (Leslie Lamport): the standard language for specifying concurrent and distributed systems, with the **TLC** model checker and the **Apalache** symbolic checker. Amazon engineers described in a widely read 2014/2015 paper how they used it to find subtle bugs in DynamoDB, S3 and other services, including bugs that needed 30+ steps to manifest. Thoughtworks' Technology Radar (November 2026 edition) still cites that DynamoDB experience and says TLA+'s awkward developer experience is no longer a blocker.
- **Quint**: an open-source specification language built on TLA+ with a TypeScript-like syntax and modern tooling. The same Radar entry notes that the syntax makes review easier, especially when AI agents help write the specification. Quint can check models with TLC or Apalache or simulate random runs.
- **Alloy**: a lightweight relational modelling language with a bounded SAT-based analyser, good for data models and structural constraints ("every file has exactly one parent").
- **SPIN / NuSMV / P**: older and domain-specific checkers; P is used in industry for distributed service models.

**Limits of model checking**: it checks a *model*, not your code (the model-code gap is real), and the state space grows exponentially with the number of processes and the size of data. You control this by **abstracting** (model two clients, not two million; model a key as one of three values) and by **bounding** (the model checker proves the property for up to N participants, which is strong evidence rather than a proof for all N).

## 3. A worked example: a lost update, found and fixed with Quint

The smallest interesting concurrency bug is the **lost update**. Two processes each want to add 1 to a shared counter. Each one *reads* the value and then *writes* back value + 1. If both read before either writes, both write the same number, and one increment disappears.

The property in plain English: **once both processes are done, the counter is 2.**

```mermaid
sequenceDiagram
    participant P1 as Process 1
    participant X as Counter x (starts at 0)
    participant P2 as Process 2
    P1->>X: read (sees 0)
    P2->>X: read (sees 0)
    P1->>X: write 0 + 1 = 1
    P2->>X: write 0 + 1 = 1
    Note over X: Final value is 1, not 2: one update was lost
```

A test would have to get the scheduler to pick exactly this interleaving. A model checker tries all of them. In Quint, the system is a state machine: **variables**, an `init` action, and the **actions** (steps) that may happen in any order, with `nondet` choosing which process moves:

```
module counter {
  // Two processes each add 1 to a shared counter. Each reads the value, then writes value + 1.
  const LOCKED: bool

  pure val PROCS = Set(1, 2)

  var x: int
  var pc: int -> str          // where each process is: "start", "read", "write" or "done"
  var seen: int -> int        // the value each process last read
  var holder: int             // which process holds the lock, 0 for nobody

  action init = all {
    x' = 0,
    pc' = PROCS.mapBy(_ => "start"),
    seen' = PROCS.mapBy(_ => 0),
    holder' = 0,
  }

  // Take the lock (or, in the unlocked model, just move on).
  action begin(p: int): bool = all {
    pc.get(p) == "start",
    if (LOCKED) all { holder == 0, holder' = p } else holder' = holder,
    pc' = pc.set(p, "read"),
    x' = x,
    seen' = seen,
  }

  action read(p: int): bool = all {
    pc.get(p) == "read",
    seen' = seen.set(p, x),
    pc' = pc.set(p, "write"),
    x' = x,
    holder' = holder,
  }

  action write(p: int): bool = all {
    pc.get(p) == "write",
    x' = seen.get(p) + 1,
    pc' = pc.set(p, "done"),
    seen' = seen,
    holder' = if (holder == p) 0 else holder,
  }

  // Once everyone is done, nothing changes (so the checker does not report a deadlock).
  action stutter = all {
    allDone,
    x' = x, pc' = pc, seen' = seen, holder' = holder,
  }

  action move = {
    nondet p = PROCS.oneOf()
    any { begin(p), read(p), write(p) }
  }

  action step = any { move, stutter }

  val allDone = PROCS.forall(p => pc.get(p) == "done")
  // Both increments must count.
  val correct = allDone implies x == 2
}

module unlocked { import counter(LOCKED = false).* }
module locked   { import counter(LOCKED = true).* }
```

The same module is instantiated twice. `unlocked` lets both processes read at once. `locked` makes a process take a lock before reading and release it after writing, so only one is ever in the read-modify-write section. Check each with the Apalache backend (needs Node and Java 17+):

```bash
npx @informalsystems/quint@0.33.1 verify counter.qnt --main=unlocked --invariant=correct
# [violation] ... error: found a counterexample

npx @informalsystems/quint@0.33.1 verify counter.qnt --main=locked --invariant=correct
# [ok] No violation found
```

I ran exactly this with Quint 0.33.1. The unlocked model produces a counterexample six states long: both processes read 0, both write 1, and the final state has `x = 1`. The locked model reports no violation. A few things to take from it:

- **A model that fails is as important as one that passes.** The unlocked variant proves the invariant has teeth: it *can* say no. A verifier that never fails proves nothing.
- **The counterexample is a story.** It is the exact interleaving to put in a bug report or a regression test.
- **The check is bounded and exhaustive within its bound.** The default is ten steps, and this model finishes in at most six moves, so for two processes that covers every behaviour. For three processes you would change `PROCS` and re-check; for an unbounded number of processes you would need a proof, not a model check.
- **What it does not establish.** It does not show that your *code* matches the model, or that the lock is implemented correctly. The model is "checked against what the code is believed to do", so it needs updating when the code changes.

Closing the **model-code gap** is its own craft. The usual tools are conformance checks: linking each model action to the function that implements it, replaying real execution traces against the model, and differential testing between a model and the implementation, as AWS does for Cedar (section 7).

## 4. Technique 2: deductive and auto-active verification

Model checking explores states. **Deductive verification** instead proves things about *code* directly, in the style of C. A. R. Hoare. A **Hoare triple** `{P} S {Q}` says: *if the precondition P holds before statement S runs, then the postcondition Q holds afterwards*. To verify a whole function you annotate it with:

- **Preconditions** (`requires`): what callers must guarantee.
- **Postconditions** (`ensures`): what the function guarantees back.
- **Loop invariants**: a condition true before the loop, preserved by every iteration, which together with the exit condition implies the postcondition.
- **Termination measures** (`decreases`): a quantity that strictly shrinks each iteration, so the loop ends.

From those, the tool generates **verification conditions**: logical formulas that must be valid for the code to be correct. It hands them to an **SMT solver** (Z3 and friends), an automated theorem prover for formulas over integers, arrays, sets and so on. Because the solver does the proof search, this style is called **auto-active**: you write the annotations, the machine does the rest. When the solver fails, you add a lemma or a stronger invariant until it succeeds.

```mermaid
flowchart LR
    CODE["Code + requires / ensures / invariant annotations"] --> VCG[Verification-condition generator]
    VCG --> SMT["SMT solver (e.g. Z3)"]
    SMT -- proved --> OK[Verified]
    SMT -- failed or unknown --> HELP["Add a lemma or stronger invariant, retry"]
    HELP --> CODE
```

**Dafny** is the best-known language built for this. Here is binary search with its full specification:

```dafny
method BinarySearch(a: array<int>, key: int) returns (index: int)
  requires forall i, j :: 0 <= i < j < a.Length ==> a[i] <= a[j]      // input is sorted
  ensures 0 <= index ==> index < a.Length && a[index] == key           // if found, it is right
  ensures index < 0 ==> forall k :: 0 <= k < a.Length ==> a[k] != key  // if not found, truly absent
{
  var low, high := 0, a.Length;
  while low < high
    invariant 0 <= low <= high <= a.Length
    // everything outside [low, high) is known not to be the key
    invariant forall i :: 0 <= i < a.Length && !(low <= i < high) ==> a[i] != key
  {
    var mid := low + (high - low) / 2;
    if a[mid] < key      { low := mid + 1; }
    else if key < a[mid] { high := mid; }
    else                 { return mid; }
  }
  return -1;
}
```

The `ensures` lines are the entire correctness statement, and the invariant is the *insight* of binary search written down: the part of the array outside the current window is already ruled out. Notice something else: `low + (high - low) / 2` avoids the integer-overflow bug that lurked in widely copied binary search implementations for years. A verifier that models machine integers would have caught it; one that models mathematical integers (as Dafny's `int` does) would not. **Which semantics the tool uses is itself part of the specification.**

Other tools in this family: **Why3**, **Frama-C** (for C), **SPARK** (a verified subset of Ada, used in avionics and railway systems), **VeriFast**, and **Boogie** (an intermediate language many tools compile to).

## 5. Technique 3: proof assistants

At the top of the ladder are **interactive theorem provers** (proof assistants): Lean 4, Rocq (the system formerly called Coq), Isabelle/HOL, and Agda. You state a theorem; you and the machine build a proof step by step with **tactics** (`simp`, `induction`, `omega`, `grind`); and a small, carefully audited **kernel** checks every step. The kernel is the TCB: if it is right, a checked proof is right, no matter how the proof was found, which is why proofs found by AI can be trusted (section 7).

Many proof assistants rest on the **Curry-Howard correspondence**: a proposition is a *type*, and a proof is a *program* of that type. Checking a proof is type-checking.

```lean
-- A program: reversing twice gives the original list.
theorem reverse_reverse {α : Type} (xs : List α) : xs.reverse.reverse = xs := by
  simp

-- A tiny function and a proof about it. `omega` decides linear arithmetic over Nat.
def double (n : Nat) : Nat := n + n

theorem double_eq (n : Nat) : double n = 2 * n := by
  unfold double
  omega
```

Proof assistants have produced the landmark results of the field:

- **seL4**: an operating-system microkernel with a machine-checked proof (in Isabelle/HOL) that its C implementation matches its specification. A 2026 article by its founder, Gernot Heiser, still describes it as the first OS kernel with such a proof, and states its limits plainly: the proof does not preclude information leakage through timing channels, verification of a multikernel configuration is still in progress, and there is no guarantee about the processor hardware itself.
- **CompCert**: a C compiler whose optimisation and code-generation passes are proved (in Coq/Rocq) to preserve program meaning.
- **CakeML** (a verified ML compiler), **Project Everest / HACL\*** (verified cryptography now shipping in major products), and the **Four Colour Theorem** and **Kepler conjecture** formalisations in mathematics.

The cost is the effort: proofs for real systems have historically run to several times the size of the code they verify, and maintaining them as the code changes is real work. This cost is the main reason adoption has been slow, and it is exactly where AI assistance is now being applied.

## 6. Technique 4: verifying Rust

Rust is unusually friendly to verification, because its ownership and borrowing rules already rule out aliasing-and-mutation bugs, which are the hardest thing to reason about in C. Several tools exploit this:

| Tool | Approach | Good for |
|---|---|---|
| **Kani** | Bounded model checking: explores all inputs up to a bound, finds panics, overflows, assertion failures, and bugs in `unsafe` code | Proof "harnesses" written like tests, run in CI |
| **Verus** | SMT-based deductive verification with `requires`/`ensures` and ghost code, for unsafe-heavy and systems code | Proving full functional correctness of low-level components |
| **Creusot / Prusti** | Deductive verification of safe Rust through specification languages | Algorithms and data structures |
| **Flux** | Refinement types for Rust (types like "an integer greater than zero") | Lightweight, type-level properties |
| **ESBMC, VeriFast** | Bounded model checking / separation logic | Unsafe code, C-style reasoning |

A Kani harness reads like a test, except the inputs are symbolic: the checker considers **every** value, not a sample.

```rust
#[cfg(kani)]
#[kani::proof]
fn index_never_out_of_bounds() {
    let len: usize = kani::any();
    let idx: usize = kani::any();
    kani::assume(len > 0 && len <= 64);       // bound the search
    kani::assume(idx < len);
    let data = vec![0u8; len];
    // For ALL len in 1..=64 and ALL idx < len, this must not panic:
    let _ = data[idx];
}
```

And a Verus function with its contract, where `ensures` is a mathematical claim the SMT solver must prove:

```rust
use vstd::prelude::*;

verus! {
    fn max_of(a: u64, b: u64) -> (r: u64)
        ensures
            r >= a && r >= b,           // at least as large as both
            r == a || r == b,           // and it is one of them
    {
        if a >= b { a } else { b }
    }
}
```

The largest public experiment is the **Verify Rust Std Lib** effort, organised with the Rust Foundation and AWS. According to the Rust Foundation's write-up, four verification tools (Kani, ESBMC, VeriFast and Flux) are integrated into continuous integration, and four more (Verus, Creusot, KRust and RAPx) were pending as of its report. A 2026 paper reports Kani running more than 16,000 proof harnesses per change in that campaign, and also gives the sober counterpoint: of 9,078 unsafe functions and safe abstractions of unsafe code in `core`, 361 were annotated with Kani function contracts. Cash prizes are offered for completing challenges, and an AWS Kani tool called Autoharness, which generates harnesses automatically, is credited with a major jump in throughput. The authors' own conclusion is that the standard library remains far from complete verification, even for safety alone.

## 7. Where the field stands (late 2026)

A summary of the evidence, with the confidence each deserves:

| Area | What is established | Source and caveat |
|---|---|---|
| **TLA+ / Quint in industry** | A systematic literature review of a decade of industrial TLA+ practice found a statistically significant upward trend in publications on industrial use; complexity and abstraction skill remain the barriers | [arXiv 2411.13722](https://arxiv.org/abs/2411.13722); a literature review, not adoption data |
| **Quint vs TLA+** | Thoughtworks Radar (Nov 2026) says the choice is a close call, weighing Quint's tooling against TLA+'s maturity | [Thoughtworks Radar: Quint](https://www.thoughtworks.com/radar/languages-and-frameworks/quint) |
| **Cedar at AWS** | The authorisation language was developed with Dafny and later moved to Lean. A Lean model that is roughly 10x smaller than the production Rust sits beside it; differential random testing compares them (about 100M tests nightly per AWS); a release does not ship unless model, proofs and differential tests are current | [Lean: Cedar use case](https://lean-lang.org/use-cases/cedar/), [AWS open-source blog](https://aws.amazon.com/blogs/opensource/lean-into-verified-software-development) |
| **Lean ecosystem** | Mathlib passes 285,000 theorems and 135,000 definitions according to a September 2026 paper; Lean's own site lists AWS, Google, Microsoft, Galois and others as users | [Lean use cases](https://lean-lang.org/use-cases/cedar/); the Mathlib figure is a paper's count |
| **Rust standard library** | Kani, ESBMC, VeriFast, Flux in CI; Verus, Creusot, KRust, RAPx pending; Kani at 16,000+ harnesses per change; coverage still small | [Rust Foundation](https://rustfoundation.org/?p=120341), [arXiv 2510.01072](https://arxiv.org/abs/2510.01072) |
| **seL4** | First OS kernel with a machine-checked implementation-correctness proof, with explicit limits (timing channels, hardware, multikernel in progress) | [Heiser 2026](https://www.trustworthy.systems/publications/papers/Heiser_26.pdf) |
| **Deterministic simulation** | FoundationDB-style simulation is mainstream in databases; TigerBeetle's simulator runs its real code against simulated network and disk (Aug 2026 post); Antithesis sells the approach as a service | [TigerBeetle](https://tigerbeetle.com/blog/2026-08-20-protocol-aware-dst), [Antithesis](https://antithesis.com/resources/deterministic_simulation_testing/) |

The pattern across these: **formal methods succeed where the cost of a bug is huge and the core is small** (a kernel, an authorisation engine, a storage protocol, a cryptographic primitive), and where verification is **integrated into CI** rather than done once and forgotten. The Cedar setup is a good template: a small executable model as the specification, proofs about the model, and relentless differential testing to keep the model and the code in step.

## 8. AI changes the economics (and the risk)

For decades the main obstacle was labour: writing specifications and proofs by hand is slow and needs rare skills. Large language models are now good enough to attack both, and formal methods are a particularly good fit for AI for one structural reason.

> **A checker does not care who wrote the proof.** An LLM can hallucinate, but it cannot make a false statement pass a sound proof checker. The kernel (or the SMT solver and its verifier) is the trust anchor, so you can use a probabilistic, untrusted generator with a deterministic, trusted verifier.

```mermaid
flowchart LR
    H[Human: intent in plain language] --> SPEC[Formal specification, human-reviewed]
    SPEC --> LLM[LLM proposes code and proof]
    LLM --> CHK{Verifier: Lean kernel / Dafny / Verus}
    CHK -- rejected, with error messages --> LLM
    CHK -- accepted --> OUT[Code proven to meet the spec]
    SPEC -. the human must still trust this part .-> OUT
```

The loop (propose, check, read the error, repair) is exactly what coding agents do well. The measurements so far, with the caveats the authors themselves give:

- **Vericoding benchmark** (September 2025): 12,504 tasks across Dafny, Verus/Rust and Lean. Off-the-shelf language models succeeded on about **82% of Dafny** tasks, **44% of Verus**, and **27% of Lean**; the authors report Dafny pure-verification success rising from 68% to 96% in roughly a year, and attribute Verus' lag partly to its separation of ghost types and a smaller training corpus. [arXiv 2509.22908](https://arxiv.org/abs/2509.22908).
- **AlgoVeri** (2026), a stricter aligned benchmark of 77 classical algorithm specifications, reported far lower numbers for one model (about 40% Dafny, 25% Verus, 8% Lean), a reminder that rates depend heavily on the benchmark's difficulty. [arXiv 2602.09464](https://arxiv.org/abs/2602.09464).
- **Specialised provers** are improving fast: a 2026 preprint on a Lean proof-search framework reports 62.3% on that same 77-task set, though that is the authors' own comparison, so treat it as a claim awaiting independent replication. [arXiv 2603.19329](https://arxiv.org/abs/2603.19329). Mistral released an open-source Lean 4 proof agent, Leanstral, in March 2026, and Lean's architect Leo de Moura has demonstrated a coding agent producing a Lean-verified proof in a 2026 talk.

**What this does not fix.** The verifier guarantees the code meets the specification. It does **not** guarantee the specification says what you meant. If an LLM writes both the spec and the proof, it can prove something trivial or subtly wrong, and the proof will be perfectly valid. A 2026 Stack Overflow interview with a formal-methods practitioner makes the related point that the hard remaining problem is verifying that the *actual code* matches the intent, and that formal methods still help after the fact by catching design problems. The workable division of labour is:

| Task | Who |
|---|---|
| Decide what correct means (the spec) | Human, carefully reviewed |
| Write the code and the proof | AI, in a loop with the checker |
| Check the proof | The kernel / solver (trusted, small) |
| Review that the spec matches intent | Human, again |

This is why I treat the specification as the *product* in verified work. A short, readable spec that a human can audit is worth more than a thousand lines of proof.

## 9. Limits and failure modes

An honest list, because "verified" has been oversold before.

1. **Spec bugs.** The classic failure: the proof is correct, the spec is wrong or incomplete. A sorting function proved to return a *sorted* list can still return an empty list unless the spec also demands the output be a *permutation* of the input. Always ask "what could a trivial, useless implementation do to satisfy this?"
2. **The model-code gap.** A model checks the model. Mitigate with traces, differential testing, and keeping the model executable (as in Cedar's Lean model).
3. **Unverified surroundings.** Studies of verified systems have found real bugs in the parts that were *not* verified or in the assumptions about the environment. The well-known compiler-fuzzing study (Csmith) found bugs in every compiler tested except the verified parts of CompCert, and its few remaining issues were in unverified front-end code. A verified core inside an unverified shell is only as good as the shell.
4. **Assumptions about hardware and the OS.** seL4's proof, for instance, assumes the processor behaves as specified; timing side channels sit outside the proof.
5. **State explosion and proof effort.** Model checking scales badly with participants and data size; deep proofs cost human time to write and *maintain*. Verify the small core, not the whole system.
6. **Liveness is subtle.** Safety properties are easy to state. "It eventually responds" needs fairness assumptions that are easy to get wrong.
7. **Semantics matter.** Mathematical integers versus 64-bit wrapping integers, floating point, concurrency memory models: the tool's idea of the language must match the real one.
8. **False confidence.** The worst outcome is a team that stops testing because "it's verified". Verification narrows the gap; tests, fuzzing and simulation still guard the boundary of what was proved.

## 10. How to start

A practical path that rewards you at each step, so you can stop when the marginal gain is not worth it:

```mermaid
flowchart TD
    A["1. Make invalid states unrepresentable with types (enums, newtypes, NonZero, typestate)"] --> B["2. Property-based tests and a fuzzer on every parser and codec"]
    B --> C{"Is there a concurrent or distributed protocol where interleavings matter?"}
    C -- yes --> D["3. Model it in Quint or TLA+; check invariants; keep an 'unfixed' variant to prove the check can fail"]
    C -- no --> E
    D --> E{"Unsafe code, arithmetic edge cases, or panics in a critical path?"}
    E -- yes --> F["4. Add Kani proof harnesses in CI"]
    E -- no --> G
    F --> G{"A small, critical algorithm or policy engine?"}
    G -- yes --> H["5. Specify and verify it in Dafny, Verus or Lean; use AI to draft proofs, the checker to accept them"]
    G -- no --> Z[Stop here: you already have strong assurance]
    H --> Z
```

What to verify first, in order of return on effort:

| Candidate | Why it pays |
|---|---|
| Commit and recovery protocols, consensus, locking | Interleavings and crashes defeat tests |
| Authorisation and access-control rules | A bug is a security hole, and the logic is small |
| Parsers and serialisers on untrusted input | Memory-safety and logic bugs, and a ready oracle (round trip) |
| Arithmetic on money, quotas, sizes | Overflow and boundary bugs |
| `unsafe` blocks | The one place Rust's guarantees pause |
| Cryptographic primitives | Subtle, catastrophic, and well-studied |

A habit I find useful: for every non-trivial system, write down **three sentences that must always be true** before writing any code. Even if you never check them mechanically, you have found out what you actually promise, and you can turn them into assertions, property tests or a model whenever you are ready.

## 11. Summary

- Formal verification proves a property for **all** behaviours of a model or program, where testing samples some.
- It is a **ladder**: types, property tests, bounded model checking, model checking of designs, auto-active verification of code, and full proof. Use the lowest rung that rules out the bug you fear.
- **Model checking** (TLA+, Quint, Alloy) is the best return for concurrent and distributed designs. **Deductive tools** (Dafny, Verus, Why3) prove code with SMT help. **Proof assistants** (Lean, Rocq, Isabelle) give the strongest guarantees at the highest effort.
- As of late 2026, production use clusters around **small, critical cores** with verification wired into CI, while AI makes writing proofs cheaper, and a **trusted checker** keeps AI-written proofs honest.
- The unsolved problems are about **specifications and the gap to the real world**, not about the proof engines. A verified answer to the wrong question is still the wrong answer.

## Sources

- Vericoding benchmark: <https://arxiv.org/abs/2509.22908>; AlgoVeri: <https://arxiv.org/abs/2602.09464>; Goedel-Code-Prover: <https://arxiv.org/abs/2603.19329>
- Rust standard library verification: <https://rustfoundation.org/?p=120341>, <https://aws.amazon.com/blogs/opensource/verify-the-safety-of-the-rust-standard-library>, <https://arxiv.org/abs/2510.01072>
- Cedar and Lean: <https://lean-lang.org/use-cases/cedar/>, <https://aws.amazon.com/blogs/opensource/lean-into-verified-software-development>
- seL4: <https://www.trustworthy.systems/publications/papers/Heiser_26.pdf>
- TLA+ industrial practice review: <https://arxiv.org/abs/2411.13722>; Thoughtworks Radar on Quint: <https://www.thoughtworks.com/radar/languages-and-frameworks/quint>
- Stack Overflow Blog, "AI says you're right, formal methods say you're wrong" (Oct 2026): <https://stackoverflow.blog/2026/10/16/formal-methods-say-you-re-wrong/>
- Hillel Wayne, "10 Misconceptions about Formal Methods": <https://buttondown.com/hillelwayne/archive/10-misconceptions-about-formal-methods>
- Leo de Moura, "Lean: How AI and Proof Automation Are Changing Mathematics": <https://leodemoura.github.io/static/aitpm2026/>

## Quiz

```quiz
{"q": "What is the key difference between testing and formal verification?", "options": ["Verification is faster to run", "Testing samples behaviours; verification checks a property against all behaviours of a model or program", "Verification does not need a specification", "Testing can only be done by hand"], "answer": 1, "why": "A test runs chosen inputs. A verifier (model checker or prover) covers every behaviour the description allows, which is why it needs a precise specification."}
```

```quiz
{"q": "Which is an example of a safety property?", "options": ["The server eventually replies", "Two nodes are never both leader in the same term", "The program terminates", "Every request is eventually served"], "answer": 1, "why": "Safety means 'nothing bad ever happens' and is violated by a finite execution. The others are liveness properties that need fairness assumptions."}
```

```quiz
{"q": "What does a model checker give you when a property fails?", "options": ["Only the message 'false'", "A concrete counterexample: the exact sequence of steps that violates the property", "A proof of the opposite", "A faster implementation"], "answer": 1, "why": "The counterexample trace is often the first evidence anyone has that the bug is possible, and it points straight at the fix."}
```

```quiz
{"q": "In the lost-update example, why is the `unlocked` variant checked as well as the `locked` one?", "options": ["To make the checker run longer", "To show the check can fail: it finds the real bug that the lock fixes", "Because Quint requires two modules", "To test a different language"], "answer": 1, "why": "A verifier that can never say no proves nothing. Reproducing the failure shows the invariant has teeth, and the counterexample shows exactly which interleaving loses an update."}
```

```quiz
{"q": "What does a passing model check of the locked counter NOT establish?", "options": ["Every interleaving of the two processes, within the step bound, satisfies the invariant", "The invariant holds for the modelled state machine", "That the real implementation matches the model and that it holds for any number of processes", "That a counterexample exists in the unlocked variant"], "answer": 2, "why": "A model is bounded (here, two processes) and is not the code. Linking the model to the implementation needs separate conformance work such as traces or differential tests, and arbitrary numbers of processes need a proof."}
```

```quiz
{"q": "In deductive verification, what is a loop invariant?", "options": ["A variable that never changes", "A condition true before the loop and preserved by each iteration, which with the exit condition implies the postcondition", "The number of iterations", "A comment describing the loop"], "answer": 1, "why": "The invariant captures the insight of the algorithm, such as 'everything outside the search window is ruled out' in binary search."}
```

```quiz
{"q": "Why can an AI-generated proof still be trusted if a proof assistant accepts it?", "options": ["Because the AI is usually right", "Because a small, audited kernel checks every step, so a false statement cannot pass regardless of who wrote the proof", "Because proofs are written in English", "Because the AI ran the tests"], "answer": 1, "why": "The trust anchor is the checker, not the generator. The remaining risk is a wrong specification, which the checker cannot detect."}
```

```quiz
{"q": "A function is proved to return a sorted list. What important thing might the specification have missed?", "options": ["That the output is a permutation of the input, so returning an empty list would also satisfy it", "That the function is written in Rust", "That the input is a list", "Nothing, sorted is a complete specification"], "answer": 0, "why": "Specification bugs are the classic failure: the proof is valid but the property is too weak. Always ask what a trivial implementation could do to satisfy the spec."}
```

```quiz
{"q": "Which tool uses bounded model checking over symbolic inputs written as 'proof harnesses' for Rust?", "options": ["Kani", "Z3 alone", "Alloy", "Cargo"], "answer": 0, "why": "Kani explores all inputs up to a bound and finds panics, overflows and failed assertions, which makes it a natural fit for CI. Verus is SMT-based deductive verification."}
```

```quiz
{"q": "According to the 2025 vericoding benchmark, which language had the highest success rate for off-the-shelf models?", "options": ["Lean", "Verus (Rust)", "Dafny", "All were equal"], "answer": 2, "why": "About 82% for Dafny, 44% for Verus and 27% for Lean on that benchmark. Rates depend heavily on benchmark difficulty, as the stricter 2026 AlgoVeri results show."}
```

```quiz
{"q": "Which statement about seL4 is accurate, according to the 2026 article by Gernot Heiser?", "options": ["It guarantees the absence of all side channels", "It has a machine-checked proof that its implementation meets its specification, with limits such as timing channels and hardware assumptions", "It proves the processor hardware is correct", "It is verified only by testing"], "answer": 1, "why": "seL4 is a landmark of proof-assistant verification, and its authors state the assumptions and limits openly, which is the right way to claim verification."}
```

```quiz
{"q": "What is the best first step on the 'how to start' path?", "options": ["Prove the whole system in Lean", "Make invalid states unrepresentable with types, then add property tests and fuzzing", "Write a TLA+ spec of every module", "Skip testing because verification is stronger"], "answer": 1, "why": "Use the lowest rung of the ladder that rules out the bug you fear. Types, property tests and fuzzing are cheap and catch a great deal before you reach for heavier tools."}
```
