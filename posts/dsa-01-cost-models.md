Data structures and algorithms are usually taught as a set of puzzles with a Big-O label. That is a fine start, and it is enough to pass many interviews, but it leaves out half the story: **the machine your code actually runs on.** Two algorithms with the same asymptotic complexity can differ in speed by a factor of fifty, and an "asymptotically worse" algorithm can beat a "better" one for every input you will ever see.

This series connects the two worlds. It combines the classic problem-solving patterns you meet in interviews and contests with the performance-engineering view: how caches, pipelines and SIMD change which algorithm wins. The goal is an engineer who can both solve the problem and explain, with numbers, why the solution is fast.

This first post sets the foundation: how to reason about cost (and where the standard model lies), how the memory hierarchy and the CPU pipeline shape real performance, how to benchmark without fooling yourself, and a map of the common problem-solving patterns that the rest of the series fills in. Everything ends with a quiz.

## 1. What "cost" means

When we say an algorithm is "fast", we mean one of several different things:

| Cost | Question | Typical tool |
|---|---|---|
| **Asymptotic time** | How does the running time grow with input size `n`? | Big-O analysis |
| **Real time** | How many nanoseconds does it take on this machine, for this input? | Benchmarks, profilers |
| **Space** | How much memory does it need, and how is it laid out? | Big-O space, memory profilers |
| **I/O** | How many blocks move between memory and disk (or cache and RAM)? | External-memory model, cache analysis |
| **Parallelism** | How much of the work can run simultaneously? | Span/work analysis, SIMD, threads |

Big-O answers only the first. It is a **model**: a deliberate simplification that is useful because it ignores details. Understanding what it ignores is the key to knowing when to trust it.

### 1.1 Asymptotic notation, precisely

For a function `f(n)` measuring the work an algorithm does:

- **O(g(n))**: an *upper bound*. `f` grows no faster than `g`, up to a constant factor, for large enough `n`.
- **Ω(g(n))**: a *lower bound*. `f` grows at least as fast as `g`.
- **Θ(g(n))**: a *tight* bound: both O and Ω.

People use "O" loosely for "tight". When someone says binary search is O(log n), they mean Θ(log n) in the worst case. Always ask *which case* (best, average, worst) and *which resource* (time, space).

How fast the common classes grow (for `n = 1,000,000`, counting abstract steps):

| Class | Name | Steps at n = 10^6 | Examples |
|---|---|---|---|
| O(1) | constant | 1 | array index, hash lookup (average) |
| O(log n) | logarithmic | ~20 | binary search, balanced tree lookup |
| O(n) | linear | 10^6 | scan an array, merge two sorted lists |
| O(n log n) | linearithmic | ~2 × 10^7 | merge sort, heap sort, building a sorted index |
| O(n²) | quadratic | 10^12 | nested loops over all pairs, bubble sort |
| O(2ⁿ) | exponential | astronomically large | brute-force subsets |

A useful rule of thumb for judging feasibility: **a modern CPU does very roughly 10^8 to 10^9 simple operations per second**, so an O(n²) algorithm is fine for `n` ≈ 10^4, doubtful at 10^5, and hopeless at 10^6; this is why problem constraints in contests and interviews hint at the intended complexity.

### 1.2 Amortized analysis

Some operations are usually cheap but occasionally expensive. **Amortized cost** is the average over a worst-case *sequence* of operations, not a probabilistic average. The standard example is the dynamic array (Rust's `Vec`, C++'s `std::vector`, Python's `list`): `push` is O(1) most of the time, but when the buffer is full it allocates a bigger one (usually double the capacity) and copies everything.

```mermaid
flowchart LR
    A["capacity 4, len 4: full"] -->|"push: allocate 8, copy 4 elements"| B["capacity 8, len 5"]
    B -->|"3 cheap pushes"| C["capacity 8, len 8: full"]
    C -->|"push: allocate 16, copy 8"| D["capacity 16, len 9"]
```

Total copying over `n` pushes is `1 + 2 + 4 + ... + n/2 < n` element copies, so the *average* per push is a constant: **amortized O(1)**. Doubling matters: growing by a fixed amount (say +10) would make the total O(n²). The same accounting applies to hash-table resizing and to union-find with path compression.

### 1.3 Recurrences and divide and conquer

Divide-and-conquer algorithms split a problem, solve the parts and combine. Their cost is a recurrence `T(n) = a·T(n/b) + f(n)`: `a` subproblems of size `n/b`, plus `f(n)` work to split and combine. The **master theorem** compares `f(n)` to `n^(log_b a)`:

| Case | Condition | Result | Example |
|---|---|---|---|
| Work dominated by the leaves | `f(n)` smaller | Θ(n^(log_b a)) | Karatsuba multiplication |
| Balanced | `f(n)` the same order | Θ(n^(log_b a) · log n) | Merge sort: `T(n) = 2T(n/2) + n` → Θ(n log n) |
| Work dominated by the root | `f(n)` larger | Θ(f(n)) | Quickselect (expected) |

You rarely need the formal theorem; drawing the recursion tree and summing each level does the same job and shows *why*.

## 2. The model's blind spot: memory is not flat

The standard model, the **RAM model**, assumes every memory access costs one unit, regardless of address. Real machines have a **memory hierarchy**, and the cost of a read spans more than two orders of magnitude depending on where the data is.

```mermaid
flowchart TB
    R["Registers: ~0 cycles"] --> L1["L1 cache: ~4 cycles, 32-64 KB per core"]
    L1 --> L2["L2 cache: ~12-14 cycles, 256 KB-2 MB per core"]
    L2 --> L3["L3 cache: ~40 cycles, several MB to tens of MB, shared"]
    L3 --> RAM["DRAM: ~200+ cycles (~60-100 ns), GBs"]
    RAM --> SSD["SSD: ~100,000+ ns"]
    SSD --> HDD["Disk seek: ~10,000,000 ns"]
```

The numbers are typical for a modern desktop or server CPU (they vary by chip; use them for their ratios). A cache hit is on the order of a nanosecond; a trip to DRAM is on the order of a hundred. **A single cache miss costs as much as several hundred arithmetic instructions.** For many programs, the question is not "how many operations?" but "how many cache misses?".

### 2.1 Cache lines and locality

Memory moves between DRAM and the cache in fixed-size blocks called **cache lines**, 64 bytes on mainstream x86 and most ARM chips. Reading one byte brings the whole 64-byte line along. That gives us the two kinds of **locality** that fast code exploits:

- **Spatial locality**: if you use an address, you will soon use nearby ones. Scanning an array walks through each cache line completely, so one miss pays for 16 `i32` values. The hardware **prefetcher** also notices sequential patterns and fetches ahead, hiding the latency.
- **Temporal locality**: if you use data, you will soon use it again, so it should stay in cache.

### 2.2 An experiment you can run: row order versus column order

A matrix in most languages (C, C++, Rust, NumPy by default) is stored **row-major**: row 0 first, then row 1, and so on. Summing it row by row walks memory sequentially; summing column by column jumps by a whole row each step.

```rust
// n x n matrix stored in one flat Vec<f32>, row-major.
fn sum_by_rows(m: &[f32], n: usize) -> f32 {
    let mut s = 0.0;
    for i in 0..n {
        for j in 0..n {
            s += m[i * n + j];        // consecutive addresses: cache-friendly
        }
    }
    s
}

fn sum_by_cols(m: &[f32], n: usize) -> f32 {
    let mut s = 0.0;
    for j in 0..n {
        for i in 0..n {
            s += m[i * n + j];        // stride of n * 4 bytes: a new cache line almost every access
        }
    }
    s
}
```

Both do exactly `n²` additions; the Big-O is identical. For a large matrix (a few thousand per side, so the data is much bigger than the cache) the column-order version is typically **several times slower**, often 5x to 20x on a desktop CPU, because nearly every access misses the cache. Run it yourself (section 4 shows how to measure properly) and you will see the model's blind spot in your own numbers. The fix in real code is to **loop in the order the data is laid out**, or to **block (tile)** the computation so a small sub-matrix stays in cache while you work on it, which is how fast matrix multiplication works.

### 2.3 Arrays beat linked structures

A linked list is O(1) to insert after a known node and O(n) to index. An array is O(1) to index and O(n) to insert in the middle. The textbook says use a list when you insert a lot. The machine says otherwise:

- A list node is a separate heap allocation; following `next` is **pointer chasing**, and each hop is a likely cache miss that the prefetcher cannot predict (the next address is unknown until the current load completes, so memory accesses cannot overlap).
- An array insertion shifts elements with `memmove`, which streams through memory at close to memory bandwidth.

For many workloads, inserting into the *middle* of a `Vec` is faster than a list for sizes up to hundreds of thousands of elements, because finding the insertion point in a list costs O(n) cache-missing hops anyway. Bjarne Stroustrup demonstrated exactly this in a well-known talk comparing `std::vector` and `std::list`. The practical rule: **default to contiguous arrays; reach for pointer-based structures only when you have measured a reason.**

The same logic explains why:

- **B-trees** (and B+ trees) beat binary trees for large sorted collections: each node holds many keys sized to a cache line or disk block, so a lookup touches far fewer lines.
- **Open-addressing hash tables** (probing within one array) often beat chained tables (a list per bucket).
- **A linear scan of a small array** beats a hash lookup or a tree walk for small `n` (a common crossover is somewhere between 16 and 64 elements), because it is branch-predictable and cache-resident.

### 2.4 Array of structs versus struct of arrays

```rust
// Array of structs (AoS): each particle's fields are together.
struct ParticleAoS { x: f32, y: f32, z: f32, mass: f32, id: u64, flags: u32 }
let particles: Vec<ParticleAoS> = /* ... */;

// Struct of arrays (SoA): each field has its own contiguous array.
struct ParticlesSoA { x: Vec<f32>, y: Vec<f32>, z: Vec<f32>, mass: Vec<f32>, id: Vec<u64>, flags: Vec<u32> }
```

If a loop only reads `x` (say, finding the maximum), the AoS layout drags the unused fields through the cache with every particle, wasting most of each 64-byte line. The SoA layout reads exactly the bytes it needs, and its contiguous `f32` array is also what SIMD instructions want (a later part of this series). AoS is better when you access *all* fields of one element together. The lesson is that **data layout is part of the algorithm**; game engines and databases organise their data around it.

## 3. The CPU pipeline and branch prediction

A modern CPU does not execute one instruction at a time. It overlaps many in a **pipeline** and executes several per cycle (instruction-level parallelism), looking ahead through the code. A `if` creates a problem: the CPU cannot know which way it goes until the condition is computed, so it **predicts** and keeps executing speculatively. A correct prediction costs nothing. A **misprediction** throws the speculative work away and restarts: roughly 15 to 20 cycles lost.

The famous demonstration is summing the elements of an array that are above a threshold:

```rust
fn sum_big(data: &[i32]) -> i64 {
    let mut s = 0i64;
    for &x in data {
        if x >= 128 { s += x as i64; }   // data-dependent branch
    }
    s
}
```

On **random** data the branch is taken about half the time with no pattern, so the predictor guesses wrong around half the time and the loop is slow. On the **same data sorted**, the branch is false for a long stretch then true for a long stretch, the predictor is almost always right, and the loop can run several times faster, although the work is identical. (Modern optimising compilers may turn this particular loop into branchless or vectorised code, which erases the effect; the principle still applies to branches the compiler cannot remove.)

Techniques that follow:

- **Branchless code**: replace the branch with arithmetic or a conditional-move (`s += (x >= 128) as i64 * x as i64`), which has no misprediction to pay.
- **Make branches predictable**: sort or partition data so decisions come in runs; separate the common case from the rare case.
- **Remove branches from inner loops** by hoisting checks outside the loop.

These matter in hot loops of tens of millions of iterations; they are noise elsewhere. That brings us to measurement.

## 4. Measuring without fooling yourself

Performance intuition is unreliable. Measure, but measure carefully, because benchmarks lie in predictable ways.

```mermaid
flowchart TD
    A["Write the benchmark"] --> B{"Is the compiler allowed to delete the work?"}
    B -- yes --> C["Wrap inputs and outputs in black_box so the result is 'used'"]
    B -- no --> D{"Optimised build? (--release / -O2/-O3)"}
    C --> D
    D -- no --> E["Rebuild with optimisations; debug builds are 10-100x slower and misleading"]
    D -- yes --> F{"Warm-up and many repetitions?"}
    E --> F
    F -- no --> G["Warm up caches and the CPU frequency; run many iterations"]
    F -- yes --> H{"Report a distribution, not a single number?"}
    G --> H
    H --> I["Compare against a baseline; check variance; vary input size"]
```

Pitfalls to avoid:

1. **Dead-code elimination.** If the result is never used, the optimiser may delete the entire computation, giving a glorious and meaningless 0 ns. In Rust use `std::hint::black_box`; other languages have equivalents.
2. **Debug builds.** Always benchmark optimised builds.
3. **Cold caches and frequency scaling.** The first run pays for page faults and cache misses; CPUs also change clock speed with load. Warm up, and repeat.
4. **Noise.** Other processes, thermal throttling and OS scheduling add variance. Report medians and spread (or confidence intervals), and use a harness that does it for you: `criterion` for Rust, Google Benchmark for C++, `pytest-benchmark` or `timeit` for Python.
5. **Unrepresentative data.** A benchmark on sorted, tiny or all-equal inputs can reward the wrong algorithm. Use realistic sizes and distributions, and vary `n` to see the curve, not a point.
6. **Measuring the wrong thing.** Profile first (`perf`, a sampling profiler, flame graphs) to find where time goes; micro-optimising code that takes 2% of the runtime is wasted effort. Donald Knuth's often-quoted line, "premature optimization is the root of all evil", comes with its context: *we should forget about small efficiencies, say about 97% of the time; yet we should not pass up our opportunities in that critical 3%.* The profiler tells you which 3% you are in.

A micro-benchmark in Rust with `criterion` looks like this:

```rust
use criterion::{black_box, criterion_group, criterion_main, Criterion};

fn bench(c: &mut Criterion) {
    let n = 2048;
    let m: Vec<f32> = (0..n * n).map(|i| i as f32).collect();
    c.bench_function("sum_by_rows", |b| b.iter(|| sum_by_rows(black_box(&m), n)));
    c.bench_function("sum_by_cols", |b| b.iter(|| sum_by_cols(black_box(&m), n)));
}
criterion_group!(benches, bench);
criterion_main!(benches);
```

## 5. Choosing a data structure

With the cost model in mind, the usual menu looks different. Costs below are the textbook asymptotics, followed by the practical remark that actually decides the choice:

| Structure | Lookup | Insert | Order? | Practical remark |
|---|---|---|---|---|
| **Array / `Vec`** | O(1) by index, O(n) by value | O(1) amortized at end | By position | Fastest default; contiguous |
| **Sorted array** | O(log n) | O(n) | Sorted | Great for read-mostly data; binary search is cache-friendly for small arrays |
| **Hash table** | O(1) average | O(1) average | None | The workhorse for "have I seen this?"; watch resize cost and bad hashes |
| **Balanced tree (BST, B-tree)** | O(log n) | O(log n) | Sorted | Needed for range queries and ordered iteration; prefer B-trees for cache |
| **Heap (priority queue)** | O(1) peek-min | O(log n) | Partial | Top-k, scheduling, Dijkstra |
| **Linked list** | O(n) | O(1) at a known node | By link | Rarely the right choice; consider only with measured evidence |
| **Trie** | O(length of key) | O(length) | Lexicographic | Prefix queries; memory-hungry |
| **Union-find (disjoint sets)** | ~O(α(n)) ≈ constant | ~constant | None | Connectivity, clustering, Kruskal |

A habit that saves effort: write down the **operations you need and their frequencies** before you choose. A structure that is perfect for "insert many, query rarely" may be wrong for the opposite.

## 6. The pattern map for problem solving

Most interview and contest problems are variations on a few dozen patterns. Recognising the pattern is most of the work. Here is the map this series will fill in, with the **trigger**: the feature of the problem statement that suggests it.

| Pattern | Trigger in the problem | Typical gain |
|---|---|---|
| **Hash map / set** | "find a pair", "have I seen this", count frequencies, group by key | O(n²) → O(n) |
| **Two pointers** | Sorted array, pair/triple with a sum, palindromes, partitioning in place | O(n²) → O(n) |
| **Sliding window** | Contiguous subarray/substring with a constraint (longest, shortest, at most k) | O(n²) → O(n) |
| **Prefix sums** | Many range-sum queries; subarray sum equals k | O(n) per query → O(1) |
| **Binary search (including on the answer)** | Sorted data, or a monotone yes/no condition "can we achieve X?" | O(n) → O(log n) |
| **Monotonic stack / deque** | "next greater element", sliding-window maximum, histograms | O(n²) → O(n) |
| **Heap / top-k** | k-th largest, merge k sorted lists, scheduling, running median | O(n log n) → O(n log k) |
| **Sorting + greedy** | Intervals, scheduling, "minimum number of ..." with a local-optimum argument | brute force → O(n log n) |
| **DFS / BFS** | Trees, graphs, grids, shortest path in unweighted graphs, connected components | structure traversal |
| **Union-find** | Dynamic connectivity, cycle detection, grouping | near-constant per op |
| **Topological sort** | Dependencies, ordering with prerequisites | O(V+E) |
| **Dynamic programming** | Overlapping subproblems and optimal substructure: counting ways, min/max cost, sequences, knapsack | exponential → polynomial |
| **Backtracking** | Generate all combinations/permutations; constraint satisfaction with pruning | exponential, pruned |
| **Bit manipulation** | Subsets as masks, XOR tricks, parity, "single number" | constant-factor and memory wins |

```mermaid
flowchart TD
    S["Read the problem"] --> A{"Need to look things up or count?"}
    A -- yes --> H["Hash map or set"]
    A -- no --> B{"Sorted array, or can sort without hurting?"}
    B -- yes --> C{"Pair or range with a sum?"}
    C -- yes --> TP["Two pointers or binary search"]
    C -- no --> G["Greedy after sorting"]
    B -- no --> D{"Contiguous subarray or substring?"}
    D -- yes --> SW["Sliding window or prefix sums"]
    D -- no --> E{"Graph, grid, tree or dependencies?"}
    E -- yes --> GR["DFS, BFS, union-find, topological sort"]
    E -- no --> F{"Overlapping subproblems or 'count the ways'?"}
    F -- yes --> DP["Dynamic programming"]
    F -- no --> BT["Backtracking with pruning, or a heap for top-k"]
```

### A worked example: Two Sum, with the cost model

*Given an array of integers and a target, return the indices of two numbers that add to the target.*

**Brute force**: try every pair, O(n²) time, O(1) space. Fine for 100 elements, hopeless for a million.

**Hash map (one pass)**: for each element `x`, look up whether `target - x` has been seen; if so, return the pair; otherwise remember `x`. O(n) time, O(n) space.

```rust
use std::collections::HashMap;

pub fn two_sum(nums: &[i32], target: i32) -> Option<(usize, usize)> {
    let mut seen: HashMap<i64, usize> = HashMap::with_capacity(nums.len());
    for (i, &x) in nums.iter().enumerate() {
        let need = target as i64 - x as i64;       // i64 avoids overflow for extreme inputs
        if let Some(&j) = seen.get(&need) {
            return Some((j, i));
        }
        seen.insert(x as i64, i);
    }
    None
}
```

Now apply the cost model, because "O(n) beats O(n²)" is not the end of the discussion:

- The hash version does `n` random memory accesses into a table that may not fit in cache. For huge `n` the cache misses dominate.
- **Sort + two pointers** is O(n log n) but touches memory sequentially. For very large arrays that already fit a sort-friendly pipeline, or when the data arrives sorted, it can be competitive. It also uses O(1) extra space if you can destroy the order (you lose original indices unless you sort pairs of `(value, index)`).
- For **tiny `n`**, the double loop wins on constants.
- **Edge cases** are part of correctness: duplicates (`[3, 3]`, target 6), negative numbers, no solution, and integer overflow.

None of these is "the" answer; the answer depends on `n`, memory, and whether the input is sorted. That is the skill this series builds: **name the pattern, state the complexity, then say what the hardware will do.**

## 7. How to practise so it sticks

1. **Solve with a method, not by memory.** Restate the problem, work a small example by hand, find the pattern, state the complexity *before* coding.
2. **Write the brute force first.** It is your correctness oracle: test the optimised solution against it on random small inputs (the property-testing idea from the testing post on this blog).
3. **Enumerate edge cases:** empty input, one element, duplicates, negatives, overflow, maximum size.
4. **After solving, compare** with other solutions and ask what each trades off.
5. **Space your repetition.** Revisit problems after a few days and a few weeks; recall is what builds the pattern library.
6. **Time the big inputs.** For a few problems, generate `n = 10^6` and measure. The curve teaches more than the proof.

## What comes next

The series continues with: **arrays, hashing and the two-pointer family** (with the hardware view of why they are fast); **trees, graphs and traversal**; **dynamic programming**; **searching, binary search and B-trees** (using a static B-tree case study to show how to beat the textbook); **sorting, heaps and selection**; and finally **SIMD and parallelism** (how one instruction processes many values, and when it applies).

## Sources and further reading

- Sergey Slotin, *Algorithms for Modern Hardware*: <https://en.algorithmica.org/hpc/>
- Thomas Cormen, Charles Leiserson, Ronald Rivest, Clifford Stein, *Introduction to Algorithms*.
- Robert Sedgewick and Kevin Wayne, *Algorithms* (4th ed.).
- Ulrich Drepper, *What Every Programmer Should Know About Memory*.
- Agner Fog's optimisation manuals, and Bjarne Stroustrup's talk on vectors versus lists.

## Quiz

```quiz
{"q": "Which statement about Big-O notation is correct?", "options": ["It gives the exact running time in seconds", "It describes how cost grows with input size, ignoring constant factors and machine details", "It always describes the best case", "It measures memory only"], "answer": 1, "why": "Big-O is a model of growth. It deliberately ignores constants, caches and hardware, which is why two algorithms with the same complexity can differ greatly in real time."}
```

```quiz
{"q": "Why is appending to a dynamic array (with capacity doubling) amortized O(1)?", "options": ["Each push is always exactly O(1)", "Resizing copies are rare, and total copying over n pushes is less than n, so the average per push is constant", "It never copies", "Because arrays are stored in registers"], "answer": 1, "why": "1 + 2 + 4 + ... + n/2 < n copies in total. Growing by a fixed amount instead would make the total quadratic."}
```

```quiz
{"q": "Merge sort has the recurrence T(n) = 2T(n/2) + n. What is its complexity?", "options": ["Θ(n)", "Θ(n log n)", "Θ(n²)", "Θ(log n)"], "answer": 1, "why": "Each of the log n levels of the recursion tree does about n work, giving Θ(n log n). This is the balanced case of the master theorem."}
```

```quiz
{"q": "What is a cache line, and why does it matter?", "options": ["A line of code that is cached", "The fixed-size block (typically 64 bytes) in which memory moves between DRAM and cache, so using one byte brings its neighbours along", "The speed of the cache", "A kind of branch"], "answer": 1, "why": "Cache lines are why sequential access is cheap (spatial locality) and why scattered access is expensive."}
```

```quiz
{"q": "Summing a large row-major matrix column by column is usually much slower than row by row because:", "options": ["It does more additions", "Each access jumps a whole row ahead, so almost every access touches a new cache line", "Columns are stored in a different language", "Row order uses SIMD only"], "answer": 1, "why": "Both do n² additions. The difference is memory access pattern: sequential accesses reuse each cache line and are prefetched, strided ones are not."}
```

```quiz
{"q": "Why is a linked list often slower than a Vec even for middle insertions?", "options": ["Lists cannot insert in the middle", "Finding the position costs O(n) pointer-chasing hops that are likely cache misses, while a Vec shifts elements with a fast sequential memmove", "Vec insertion is O(1)", "Lists use more registers"], "answer": 1, "why": "Pointer chasing serialises memory accesses and defeats the prefetcher. Contiguous memory is the default; use lists only with measured evidence."}
```

```quiz
{"q": "On random data, a data-dependent `if` in a hot loop is slow mainly because of:", "options": ["Integer overflow", "Branch mispredictions that flush the pipeline (~15-20 cycles each)", "Too many variables", "The compiler refusing to build"], "answer": 1, "why": "With no pattern, the predictor guesses wrong about half the time. Sorting the data (or removing the branch) makes the loop much faster."}
```

```quiz
{"q": "A micro-benchmark reports 0 ns for your function. What is the most likely cause?", "options": ["Your function is infinitely fast", "The optimiser removed the unused computation (dead-code elimination); use black_box", "The CPU is too slow", "Rust measures in microseconds"], "answer": 1, "why": "If the result is never used, the compiler may delete the work. Use black_box on inputs and outputs and always benchmark optimised builds."}
```

```quiz
{"q": "Knuth's quote about premature optimisation is best summarised as:", "options": ["Never optimise", "Ignore small efficiencies most of the time, but do optimise the critical few percent that a profiler identifies", "Always optimise first", "Optimise only memory"], "answer": 1, "why": "The full quote says to forget small efficiencies about 97% of the time, yet not to pass up the opportunities in the critical 3%."}
```

```quiz
{"q": "A problem asks for the longest substring with at most k distinct characters. Which pattern is the best first guess?", "options": ["Sliding window", "Topological sort", "Union-find", "Bit manipulation"], "answer": 0, "why": "Contiguous subarray/substring with a constraint is the textbook trigger for a sliding window with a hash map of counts."}
```

```quiz
{"q": "When would you prefer a struct-of-arrays layout over an array of structs?", "options": ["When you always access every field of one element together", "When a loop reads only some fields across many elements, so unused fields would waste cache and SIMD bandwidth", "Never", "Only in garbage-collected languages"], "answer": 1, "why": "SoA reads exactly the bytes the loop needs and gives contiguous arrays that vectorise well. AoS is better when whole elements are used together."}
```

```quiz
{"q": "In Two Sum, why can the O(n) hash-map solution still lose to a simpler method?", "options": ["Hashing is always slower than loops", "It does n random accesses into a table that may exceed the cache, and for tiny n the double loop's constants win; sorted input also suits two pointers", "Hash maps cannot store integers", "It is O(n²)"], "answer": 1, "why": "Asymptotics say what wins as n grows; constants, memory layout and input shape decide in practice. State the complexity, then reason about the hardware."}
```
