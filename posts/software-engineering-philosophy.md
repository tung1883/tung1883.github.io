Most arguments about code quality are really arguments about **time**. Code that is quick to write today and code that is quick to change in a year are often different code, and every school of software design is an answer to the same question: *how do I keep the cost of change from growing faster than the software does?*

This post collects the ideas worth knowing, from John Ousterhout's *A Philosophy of Software Design*, Martin Fowler's writing on refactoring and evolutionary design, Kent Beck's test-driven development, and Robert Martin's *Clean Code*, plus the older work they all stand on (Parnas, Brooks, Hickey). Where they agree, I treat it as solid. Where they disagree, I say so and explain which side I take and why. Everything ends with a short quiz so you can check that the ideas stuck.

## 1. The only problem: complexity

Start with the definition that makes the rest of the post make sense. Ousterhout defines complexity as **anything related to the structure of a system that makes it hard to understand and modify**. It is not about size, and it is not about how clever the algorithms are. A 500,000-line system with clean boundaries can be simpler to work in than a 5,000-line one where everything touches everything.

Complexity shows up in three symptoms, and learning to name them is the first skill:

| Symptom | What it feels like | Example |
|---|---|---|
| **Change amplification** | A small change forces edits in many places | Changing a colour means touching forty files because the hex value is pasted everywhere |
| **Cognitive load** | You must hold a lot in your head to make a safe change | A function that only works if three other modules were initialised in a specific order |
| **Unknown unknowns** | You cannot tell what you need to change, or what will break | A config key read through string concatenation, so a text search never finds its users |

Unknown unknowns are the worst of the three. The other two are annoying but visible: you can see that the change is big, or that the code is dense. With unknown unknowns you ship the change and learn from production what you missed.

Two root causes produce all three symptoms:

- **Dependencies**: a piece of code cannot be understood or changed in isolation.
- **Obscurity**: important information is not obvious (a vague name, a hidden side effect, an undocumented invariant).

```mermaid
flowchart LR
    D[Dependencies] --> CA[Change amplification]
    D --> CL[Cognitive load]
    O[Obscurity] --> CL
    O --> UU[Unknown unknowns]
    CA --> S[Slower, riskier change]
    CL --> S
    UU --> S
    S --> P[Pressure to hack around it]
    P --> D
    P --> O
```

The arrow from the bottom back to the top is the important one. Complexity is **incremental**: no single shortcut ruins a codebase. Each one adds a small dependency or a small obscurity, and the slower change gets, the more tempting the next shortcut becomes. That feedback loop is why codebases rot even when every individual decision looked reasonable.

### Essential versus accidental complexity

Fred Brooks drew the useful distinction in his 1986 essay *No Silver Bullet*. **Essential complexity** comes from the problem itself: a file system really does have to manage blocks, crashes and concurrent access, and no tool will make that go away. **Accidental complexity** is what we add: awkward tooling, leaky abstractions, accidental coupling. Brooks's claim was that no single technique would give a tenfold improvement because most of the accidental complexity had already been removed. The practical reading: spend your design effort on *not adding* accidental complexity, and accept that the essential part has to be learned and respected, not wished away.

Rich Hickey's talk *Simple Made Easy* sharpens the vocabulary. **Simple** means "not intertwined" (one fold, one braid). **Easy** means "near at hand, familiar". A framework that lets you ship in an afternoon is easy. Whether it is simple depends on how many concerns it braids together underneath. Confusing the two is how teams end up with systems that were easy to start and impossible to finish.

## 2. Modules should be deep

The central tool in *A Philosophy of Software Design* is the **deep module**. Think of a module (a class, a crate, a service, a function) as a rectangle. The top edge is its **interface**: everything a caller must know in order to use it correctly. The area is its **implementation**: the functionality it provides.

- A **deep** module has a small interface that hides a lot of functionality.
- A **shallow** module has an interface nearly as complicated as what it does.

The benefit of a module is the functionality it provides. The cost is the interface it forces callers to learn. Deep modules maximise benefit minus cost.

```mermaid
flowchart TB
    subgraph Deep["Deep module"]
        direction TB
        DI["Interface: open(path) -> Reader"]
        DIMPL["Implementation: buffering, retries, encoding detection, caching, locking, platform quirks"]
        DI --- DIMPL
    end
    subgraph Shallow["Shallow module"]
        direction TB
        SI["Interface: setBufferSize, setRetryCount, setEncoding, setCache, lock, unlock, flush, open, read, close"]
        SIMPL["Implementation: a few lines each"]
        SI --- SIMPL
    end
```

The classic example is the Unix file API. Five calls (`open`, `read`, `write`, `lseek`, `close`) hide file systems, disk scheduling, caching, permissions, device drivers and network file systems. The interface has barely changed in fifty years while the implementation changed completely, which is the whole point.

The anti-example is a Java-style stack of wrapper classes where reading a file means composing `new BufferedReader(new InputStreamReader(new FileInputStream(...)))`. Each class is tiny, each is "single-responsibility", and the caller has to understand three of them to do one thing. The default behaviour (buffering) is something nearly everyone wants, yet it is opt-in, so the interface leaks the implementation.

### A concrete code example

Here is a shallow design in TypeScript. Every step is the caller's problem:

```ts
// Shallow: the caller drives the protocol and must get the order right.
const conn = new Connection(host, port);
conn.setTimeout(5000);
conn.setRetries(3);
conn.connect();
conn.authenticate(token);
const reply = conn.send(request);
conn.close();
```

A deeper version hides the sequence, supplies sensible defaults, and makes the correct usage the only possible usage:

```ts
// Deep: one call; timeouts, retries and cleanup are decisions made once, inside.
const reply = await client.request({ url, token, body });
```

The second one is not "less flexible" in any way that matters to 95% of callers. If someone genuinely needs a custom retry policy, expose it as an **optional** parameter with a good default. Ousterhout calls this making the common case simple: *the interface should be easy to use for the common case, and the complexity of rare cases should not leak into everyone else's code*.

### Information hiding and its enemies

Deep modules are possible because of **information hiding**, an idea from David Parnas's 1972 paper *On the Criteria to Be Used in Decomposing Systems into Modules*. Parnas compared two ways of splitting a program into modules. One split followed the steps of the flowchart (read input, sort, write output). The other hid each design decision that was likely to change inside one module. The second survived change; the first did not, because every module knew about the shared data format.

The failure mode is **information leakage**: the same design decision is reflected in several modules. If the file format changes and three modules must change together, they were never really separate modules. Ousterhout adds a subtler cousin, **temporal decomposition**, where code is split by *when* things happen (read, process, write) instead of by what knowledge each part owns. The read step and the write step both end up knowing the format, so the format leaks.

A good test for any boundary: **if this decision changed, how many places would have to change?** If the answer is "one module", the boundary is real.

## 3. Pull complexity downwards, and define errors out of existence

Two corollaries change how you write APIs.

**Pull complexity downward.** When a module has a choice between making its own code simpler and making its callers' code simpler, it should usually take the burden itself. A module is written once and used many times, so a bit of internal complexity pays back. The temptation to the contrary is "configuration parameters": every `setSomething` you expose is a decision you pushed onto every caller, most of whom do not have the context to make it.

**Define errors out of existence.** Exceptions and error codes are a large source of complexity, because every call site must handle each failure. The strongest fix is to change the *definition* of the operation so the error cannot occur.

- Ousterhout's example is Tcl's `unset`, which used to throw if the variable did not exist. Almost every caller wanted "make sure this variable does not exist", so changing the semantics to *succeed if already absent* removed a whole class of error handling.
- File deletion shows the same thing. Windows refuses to delete a file that is open, which pushes retries and race handling onto every caller. Unix `unlink` removes the name immediately and lets open handles keep working until closed. The operation is defined so the error does not exist.
- Rust's `Vec::truncate(len)` has no effect when `len` is larger than the current length, instead of failing. Choosing total functions (defined for every input) over partial ones is "defining errors out of existence" at the API level, and a type such as `NonZeroU32` does the same job at the type level by making the bad value impossible to construct.

```mermaid
flowchart TD
    A[Operation can fail in some case] --> B{Can the case be made a normal outcome?}
    B -- yes --> C[Redefine the operation so it succeeds with a sensible result]
    B -- no --> D{Can the caller prevent it with a better type?}
    D -- yes --> E[Make the invalid state unrepresentable]
    D -- no --> F{Can you handle it in one place?}
    F -- yes --> G[Handle it centrally, e.g. in the module boundary]
    F -- no --> H[Expose the error, document it, test it]
```

The ladder matters. Exposing an error is the last resort, not the default, but when you reach it you should be loud and precise about it: a distinct error type, a clear message, and a test that provokes it.

One caveat: defining errors out of existence is not the same as swallowing them. Making `delete` idempotent is fine because the caller's *goal* (the thing is gone) is met either way. Silently ignoring a failed write is hiding a problem. The test is whether the postcondition the caller cares about holds.

## 4. Strategic versus tactical programming

Ousterhout draws a sharp line between two mindsets.

- A **tactical programmer** wants the current feature done as fast as possible. Each hack is "just this once", and each one adds a little complexity.
- A **strategic programmer** treats good design as the primary goal and working code as a consequence. They invest a modest, continuing amount of time (Ousterhout suggests on the order of 10 to 20 percent) in designing well and cleaning up as they go.

The argument is economic. Tactical programming is faster *this week*, and it is slower from some crossover point onward, because complexity compounds.

```mermaid
xychart-beta
    title "Cumulative features delivered (illustrative, not measured data)"
    x-axis "Time" [W1, W2, W3, W4, W5, W6, W7, W8, W9, W10, W11, W12]
    y-axis "Features" 0 --> 60
    line "Tactical" [6, 12, 17, 21, 24, 26, 28, 29, 30, 31, 31, 32]
    line "Strategic" [4, 9, 14, 20, 26, 32, 38, 44, 50, 55, 59, 60]
```

The chart is a schematic of the claim, not data. What matters is the **shape**: the strategic curve starts below and crosses above. Martin Fowler calls the same idea the **Design Stamina Hypothesis**: good design costs a bit up front and pays back, and the break-even point is *weeks*, not years. His related argument in *Is High Quality Software Worth the Cost?* is that high internal quality is not a luxury you trade against speed, because bad internal quality slows you down within a single release cycle. The cost of "cruft" (his word for the gunk that accumulates) shows up in the time to add each new feature.

Ousterhout is also careful about the opposite error. Do not spend months designing the perfect system before writing code; that is the waterfall failure. The investment is small and continuous: when you touch a module, leave it a little better, and when you write an interface, spend ten extra minutes on it.

### Technical debt, properly

Ward Cunningham's original metaphor was precise: shipping code that reflects an incomplete understanding is like taking a loan, which is fine if you *pay it back* by refactoring once you understand more. Fowler's **Technical Debt Quadrant** classifies debt along two axes:

| | Reckless | Prudent |
|---|---|---|
| **Deliberate** | "We don't have time for design" | "We must ship now and deal with the consequences" |
| **Inadvertent** | "What's layering?" | "Now we know how we should have done it" |

The prudent-deliberate corner is the only one that matches the metaphor, and the others are mostly excuses or ignorance. The discipline is to make the debt *visible* (a ticket, a comment with context, a failing-but-ignored test) so that repayment is a decision rather than archaeology.

## 5. Refactoring: change structure without changing behaviour

Fowler's *Refactoring* defines the activity precisely: a **refactoring** is a small, behaviour-preserving transformation. Each step is tiny (extract function, rename, inline variable, move method), and after each one the tests still pass. The power comes from the composition of many safe steps, not from heroic rewrites.

```mermaid
stateDiagram-v2
    [*] --> Green: tests pass
    Green --> Edit: apply one small transformation
    Edit --> Run: run the tests
    Run --> Green: still green, keep going
    Run --> Revert: red, undo the step
    Revert --> Green
    Green --> [*]: structure is better, behaviour is identical
```

Two rules keep refactoring honest:

1. **Never mix structure changes and behaviour changes in the same step.** Kent Beck makes the same point in *Tidy First?*: separate "tidyings" (structure) from feature changes (behaviour), ideally in separate commits, so each can be reviewed and reverted independently.
2. **You need tests, or you are not refactoring, you are editing and hoping.** Without a safety net you cannot know that behaviour was preserved.

Fowler also describes **opportunistic refactoring** (the "Boy Scout Rule" that Robert Martin popularised: leave the campsite cleaner than you found it). When a change is hard, first make the change easy (refactor), then make the easy change. This is the practical form of strategic programming.

## 6. Test-driven development

Kent Beck's TDD is a rhythm, not a testing strategy:

1. **Red**: write a small failing test for the next bit of behaviour.
2. **Green**: write the simplest code that makes it pass.
3. **Refactor**: clean up both the code and the test while everything is green.

```mermaid
stateDiagram-v2
    direction LR
    [*] --> Red
    Red --> Green: write just enough code
    Green --> Refactor: remove duplication, improve names
    Refactor --> Red: next behaviour
    Refactor --> [*]
```

Robert Martin states it as three laws: write no production code except to make a failing test pass; write no more of a test than is sufficient to fail (a compile failure counts); write no more production code than is sufficient to pass the one failing test.

What TDD actually buys you is easy to misdescribe. It is **not** primarily regression protection (any test gives you that). The benefits that matter are:

- **A design feedback loop.** Writing the test first forces you to use your API before you have built it. Awkward tests mean an awkward interface, and you find out in minutes.
- **Small steps.** When a step fails, the cause is in the last few lines.
- **A habit of making the code testable**, which correlates strongly with decoupled design.
- **Documentation that executes.**

TDD is also genuinely contested. David Heinemeier Hansson's 2014 "TDD is dead. Long live testing." argued that strict test-first drove damaging design (excess indirection to isolate units). Ousterhout is likewise sceptical of insisting on test-first for everything, and he and Robert Martin published a public discussion of exactly this disagreement. My reading of the dispute:

- **Test-first is excellent for well-specified, logic-heavy code** (parsers, algorithms, protocol handling, state machines), where inputs and outputs are crisp.
- **Test-first is weaker when you are still discovering the design**, as in exploratory UI work or a new abstraction. There, a short spike followed by tests is often better, provided you actually write the tests.
- What is *not* optional is having fast, trustworthy tests before you refactor.

Beck's **four rules of simple design**, in priority order, are a compact checklist for what "refactor" means: the code passes all the tests, reveals its intention, has no duplication, and has the fewest elements (classes, methods, lines). Notice that "passes the tests" outranks everything and "fewest elements" is last: **clarity beats brevity, duplication of knowledge beats cleverness**.

## 7. Clean Code: what to keep, what to question

Robert Martin's *Clean Code* (2008) has shaped a generation's habits: meaningful names, small functions, the Single Responsibility Principle, the Boy Scout Rule, and the SOLID principles.

| SOLID principle | One-line meaning | What I take from it |
|---|---|---|
| **S**ingle Responsibility | A module should have one reason to change | Group code by *who asks for the change* |
| **O**pen/Closed | Open for extension, closed for modification | Add behaviour by adding code, not by editing a hot path |
| **L**iskov Substitution | Subtypes must be usable wherever the base type is | If your subclass needs `if (x is Special)`, the hierarchy is wrong |
| **I**nterface Segregation | Clients should not depend on methods they do not use | Narrow interfaces, in line with deep, focused modules |
| **D**ependency Inversion | Depend on abstractions, not on concrete details | Business rules should not import the database driver |

The **dependency rule** of *Clean Architecture* is the same idea at system scale: source-code dependencies point inward, toward policy, never toward detail.

```mermaid
flowchart TB
    subgraph Outer["Details (change often)"]
        UI[UI / HTTP]
        DB[(Database)]
        EXT[External services]
    end
    subgraph Mid["Adapters"]
        CTRL[Controllers / presenters]
        REPO[Repository implementations]
    end
    subgraph Inner["Policy (change rarely)"]
        UC[Use cases]
        ENT[Domain entities]
    end
    UI --> CTRL --> UC --> ENT
    DB --> REPO
    REPO -. implements .-> UC
    EXT --> REPO
```

Where I part ways with a literal reading of *Clean Code* is on **function size and comments**, and here Ousterhout's critique is persuasive. Splitting a function into many tiny ones can *increase* complexity: you replace one function with a long interface to several shallow ones, each of which can only be understood alongside the others. The heuristic I use instead:

> Split a function when it does two **separable** things with different reasons to change, or when a piece can be given a name and an interface that make the caller *simpler to understand*. Do not split merely to hit a line count.

```mermaid
flowchart TD
    Q1{Is the function long?} -- no --> KEEP[Leave it]
    Q1 -- yes --> Q2{Does it mix two concerns with different reasons to change?}
    Q2 -- yes --> SPLIT[Split along the seam, give each part a deep interface]
    Q2 -- no --> Q3{Can I name a piece so the caller reads simpler?}
    Q3 -- yes --> EXTRACT[Extract it]
    Q3 -- no --> KEEP
```

On **comments**, the view that "a comment is a failure to express yourself in code" goes too far. Code can say *what* happens; it cannot say *why this approach*, *what the invariant is*, or *what a caller may assume*. Ousterhout's position, which I share, is that comments are essential for the parts that are not obvious from the code: interface contracts, units, invariants, rejected alternatives, and the reasoning behind a surprising choice. Write the interface comment *first*; if it is hard to write, the design is probably wrong.

## 8. Design it twice, and keep it obvious

Two more habits from Ousterhout cost little and pay a lot:

- **Design it twice.** Before committing to an interface, sketch at least two substantially different alternatives and compare them. Your first idea is rarely your best, and the comparison reveals what actually matters.
- **Obviousness.** A reader should be able to guess what code does and be right. Vague names (`data`, `handle`, `manager`), generic containers (a `Pair<Integer, Integer>` whose meaning is in someone's head), and hidden side effects all reduce obviousness. A good name is a compressed comment.

Alongside these, Fred Brooks's and Rob Pike's old advice still holds: show me your data structures and I will not need your code. Most of the design lives in what the types and tables can represent. If invalid states cannot be represented, a whole category of bugs and a whole category of tests disappear.

## 9. Where the schools agree and where they disagree

```mermaid
flowchart LR
    subgraph Agree["Shared ground"]
        A1[Complexity is the enemy]
        A2[Hide information behind interfaces]
        A3[Design continuously, in small steps]
        A4[Fast feedback beats big plans]
    end
    subgraph Differ["Real disagreements"]
        D1[Function size: tiny vs cohesive]
        D2[Comments: avoid vs essential]
        D3[Test-first: always vs where it helps]
    end
```

| Topic | Ousterhout | Fowler | Beck | Martin |
|---|---|---|---|---|
| Core concern | Reduce complexity via deep modules | Keep software changeable via refactoring | Short feedback loops, courage to change | Readable, well-structured code |
| Small functions | Often harmful if overdone | Extract when it clarifies | Neutral | Strongly favours very small functions |
| Comments | Essential for the non-obvious | Comment on why, not what | Prefer expressive code | Sceptical; often a smell |
| TDD | Sceptical of strict test-first | Supports it as a tool | Originator | Advocates strongly |
| Up-front design | Some, then iterate | Evolutionary design | Emergent design | Architecture boundaries early |

My synthesis is simple to state, even if hard to practise: **deep modules from Ousterhout, refactoring discipline from Fowler, tight test feedback from Beck, and the naming and dependency hygiene from Martin, with each applied as a tool rather than a rule.** A rule says "functions under 10 lines". A principle says "make the caller's job simpler". The second one survives contact with real code.

## 10. A working checklist

Use this when reviewing your own design:

1. Can I describe the module's interface in a sentence, and would a newcomer use it correctly the first time?
2. If this design decision changed, how many modules would change? (Aim for one.)
3. Which errors can I define out of existence rather than propagate?
4. Where am I pushing a decision onto callers through a parameter they cannot reasonably set?
5. Does the name tell the truth, including side effects?
6. What does the comment say that the code cannot?
7. Am I mixing a structural change and a behavioural change in one step?
8. Could I explain why this is the second-best design I considered?
9. What is the fastest test that would tell me I broke something?
10. Is there debt here I took on deliberately, and is it written down?

## Further reading

- John Ousterhout, *A Philosophy of Software Design* (2nd ed.), and his public discussion with Robert Martin comparing it to *Clean Code*.
- Martin Fowler, *Refactoring* (2nd ed.), plus his essays on the Design Stamina Hypothesis, technical debt and *Is High Quality Software Worth the Cost?*.
- Kent Beck, *Test-Driven Development: By Example* and *Tidy First?*.
- Robert C. Martin, *Clean Code* and *Clean Architecture*.
- David Parnas, *On the Criteria to Be Used in Decomposing Systems into Modules* (1972).
- Fred Brooks, *No Silver Bullet* (1986); Rich Hickey, *Simple Made Easy* (2011).

## Quiz

```quiz
{"q": "Which of these is the best definition of complexity in the sense used in this post?", "options": ["The number of lines of code in a system", "Anything about a system's structure that makes it hard to understand and modify", "The use of advanced algorithms", "The number of developers on a team"], "answer": 1, "why": "Complexity is about difficulty of understanding and changing, not size or cleverness. A large, well-structured system can be less complex than a small tangled one."}
```

```quiz
{"q": "A config key is built by string concatenation, so searching the code never finds its users. Which symptom of complexity is this the clearest example of?", "options": ["Change amplification", "Cognitive load", "Unknown unknowns", "Technical debt"], "answer": 2, "why": "You cannot tell what a change will affect. The other two symptoms are visible; unknown unknowns are discovered only after something breaks."}
```

```quiz
{"q": "What makes a module 'deep'?", "options": ["It has many layers of inheritance", "It has a small interface that hides a lot of functionality", "It is stored deep in the directory tree", "It has a large number of public methods"], "answer": 1, "why": "Depth is the ratio of functionality to interface. A deep module gives callers a lot for little to learn; the Unix file API is the standard example."}
```

```quiz
{"q": "Parnas's information hiding says to split a system into modules by:", "options": ["The order of steps in a flowchart", "The design decisions likely to change, each hidden in one module", "The size of the code", "The team that owns each part"], "answer": 1, "why": "Splitting by flowchart steps (temporal decomposition) makes every module know the shared data format. Hiding each changeable decision keeps change local."}
```

```quiz
{"q": "Making `unset` succeed when the variable is already absent is an example of:", "options": ["Defining errors out of existence", "Swallowing errors", "Premature optimisation", "The Open/Closed Principle"], "answer": 0, "why": "The caller's goal (the variable is gone) holds either way, so the operation is redefined so that case is not an error. This differs from swallowing a real failure, where the caller's goal is not met."}
```

```quiz
{"q": "According to the strategic-versus-tactical argument, tactical programming is:", "options": ["Always slower than strategic programming", "Faster at first, then slower once accumulated complexity outweighs the shortcuts", "Faster for the whole life of a project", "Only suitable for prototypes that are thrown away"], "answer": 1, "why": "The curves cross: strategic work starts a little slower and pulls ahead, which is the Design Stamina Hypothesis. Throwaway prototypes are one case where tactical is fine, but it is not the claim here."}
```

```quiz
{"q": "Which statement about refactoring is correct?", "options": ["It adds features while cleaning up code", "It changes structure while preserving behaviour, in small steps, with tests as a safety net", "It requires rewriting the module from scratch", "It is only done at the end of a project"], "answer": 1, "why": "A refactoring is a small behaviour-preserving transformation. Mixing it with behaviour changes makes both harder to review and revert."}
```

```quiz
{"q": "In the TDD cycle, what is the correct order?", "options": ["Green, Red, Refactor", "Red, Green, Refactor", "Refactor, Red, Green", "Red, Refactor, Green"], "answer": 1, "why": "Write a failing test (red), make it pass with the simplest code (green), then improve the design while the tests stay green (refactor)."}
```

```quiz
{"q": "Which is NOT a main benefit of TDD, as argued in this post?", "options": ["A design feedback loop on your API", "Taking small steps so failures are easy to locate", "Guaranteeing the code has no bugs", "Encouraging testable, decoupled design"], "answer": 2, "why": "Tests show the presence of bugs for the cases you wrote, never the absence of bugs. That gap is exactly what fuzzing and formal methods address."}
```

```quiz
{"q": "Ousterhout's main criticism of splitting everything into very small functions is that it can:", "options": ["Make the program slower at runtime", "Replace one function with many shallow ones whose interfaces must be understood together, increasing complexity", "Break the type system", "Make the tests fail"], "answer": 1, "why": "Small size is not the goal. If the pieces cannot be understood independently, you have added interface surface without hiding anything."}
```

```quiz
{"q": "A quick test for a module boundary: 'if this decision changed, how many places would have to change?' What is the ideal answer?", "options": ["Zero", "One module", "All of them, so nothing is forgotten", "It does not matter"], "answer": 1, "why": "If a decision is hidden inside one module, a change to it is local. If several modules must change together, the information has leaked across the boundary."}
```

```quiz
{"q": "Which pairing of idea and author is correct?", "options": ["Design Stamina Hypothesis: Kent Beck", "Deep modules: John Ousterhout", "Four rules of simple design: Martin Fowler", "Technical Debt metaphor: Robert Martin"], "answer": 1, "why": "Deep modules are Ousterhout's. The Design Stamina Hypothesis is Fowler's; the four rules of simple design come from Beck's XP circle; the debt metaphor originates with Ward Cunningham."}
```
