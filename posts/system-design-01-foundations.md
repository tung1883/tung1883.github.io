System design is the discipline of deciding **what the parts of a system are, how they talk, and what happens when things break**, before and while you write the code. It is where most of the expensive mistakes live: a wrong boundary or a wrong consistency choice cannot be fixed with a faster server or a better framework.

This series covers the fundamentals of data systems (replication, partitioning, transactions and consensus), the vocabulary of object-level design, and a practical map of distributed-system patterns (domain-driven design, sagas, the outbox, resilience, observability, deployment), organised around a useful mental model: **Design, then Build, then Run**.

This first post builds the foundation everything else rests on: the three properties every system is judged by, how to measure load and latency honestly, the trade-offs hidden inside the word "consistency", architectural styles and why they exist, back-of-the-envelope estimation, and a repeatable framework for a design discussion. At the end there is a quiz.

## 1. The three goals: reliable, scalable, maintainable

Kleppmann opens his book with three words that organise the whole subject. Almost every design decision can be traced back to one of them.

```mermaid
flowchart TB
    G["A good data system"] --> R["Reliable: keeps working correctly when things go wrong"]
    G --> S["Scalable: copes sensibly as load grows"]
    G --> M["Maintainable: many people can work on it productively over time"]
    R --> R1["Hardware faults"]
    R --> R2["Software faults"]
    R --> R3["Human errors"]
    S --> S1["Describe load"]
    S --> S2["Describe performance"]
    S --> S3["Scale up or out"]
    M --> M1["Operability"]
    M --> M2["Simplicity"]
    M --> M3["Evolvability"]
```

### 1.1 Reliability: faults are not failures

A **fault** is one component deviating from its specification. A **failure** is the whole system stopping providing the service to the user. The goal is a **fault-tolerant** system: faults happen constantly, but they are contained and do not become failures. You cannot reduce the fault rate to zero, so you design for it.

Three sources of faults:

| Kind | Example | Defence |
|---|---|---|
| **Hardware** | Disk dies, RAM flips a bit, power cut, network cable pulled | Redundancy (RAID, replicas, multiple zones), health checks, fast failover |
| **Software** | A bug triggered by a rare input, a runaway process eating memory, a cascading failure where one slow service drags others down | Careful design and testing, isolation (process limits, bulkheads), monitoring, and chaos testing that *deliberately* kills things |
| **Human** | A bad config push, a wrong command in production | Well-designed interfaces, sandboxes, easy rollback, gradual rollouts, good tooling. Studies of large internet services consistently find operator error a leading cause of outages |

A practical consequence: **test the failure paths.** Netflix's Chaos Monkey is the famous example of a tool that randomly kills instances in production so teams learn that their redundancy actually works. A fault-tolerance mechanism that has never been exercised is a hypothesis, not a feature.

### 1.2 Availability in numbers

"High availability" is usually expressed in nines of uptime. The numbers are worth memorising because they connect a marketing claim to real time:

| Availability | Downtime per year | Downtime per month |
|---|---|---|
| 99% ("two nines") | 3.65 days | 7.3 hours |
| 99.9% ("three nines") | 8.76 hours | 43.8 minutes |
| 99.99% ("four nines") | 52.6 minutes | 4.4 minutes |
| 99.999% ("five nines") | 5.26 minutes | 26 seconds |

Two observations. First, each extra nine is roughly ten times harder and costs far more. Second, **availability composes multiplicatively across dependencies in a chain**: if your request needs three services in series each at 99.9%, the best you can offer is about 99.7%. Redundancy (parallel components) raises availability; serial dependencies lower it. This is why a service that calls many others must treat their failure as normal.

## 2. Scalability: describing load and performance

"Our system scales" is meaningless until you say **scales in what, from what to what?** Scalability is the ability to keep performance acceptable as **load** grows, and you first need to describe load in numbers.

### 2.1 Load parameters

A **load parameter** is whatever number best captures the stress on your system: requests per second to a web server, the read/write ratio of a database, the number of simultaneous users, the cache hit rate. Which parameters matter depends on the architecture.

Kleppmann's worked example is a social network's home timeline (Twitter's, circa 2012: roughly 4,600 new tweets per second on average, peaking around 12,000, while home-timeline reads were about 300,000 per second). The data volume is not the hard part; the hard part is **fan-out**: each user follows many accounts and is followed by many. There are two ways to build the timeline:

```mermaid
flowchart LR
    subgraph A["Approach 1: fan-out on READ"]
        direction TB
        A1["Tweet is stored once"] --> A2["On timeline request: query tweets of everyone I follow, merge, sort"]
    end
    subgraph B["Approach 2: fan-out on WRITE"]
        direction TB
        B1["Tweet is stored"] --> B2["Push it into the cached timeline of every follower"]
        B2 --> B3["Timeline request is a cheap cache read"]
    end
```

Approach 1 makes writes cheap and reads expensive. Approach 2 makes reads cheap and writes expensive, and since reads outnumber writes by about 60 to 1 here, it wins for most users. But a celebrity with 30 million followers turns one tweet into 30 million cache writes. The real answer is a **hybrid**: fan out on write for ordinary users, and merge celebrity tweets in at read time. The lesson generalises: **the right design depends on the distribution of the load, not only its average.**

### 2.2 Performance: latency, throughput and percentiles

Two different measurements get confused:

- **Throughput**: how many things per second the system handles (requests/s, records processed/hour). Matters for batch and capacity.
- **Response time / latency**: how long one request takes, from the client's view. Matters for interactive systems.

(Strictly, *latency* is the time a request waits to be handled and *response time* is what the client sees including queueing and service time, but people use them interchangeably.)

Response time is not one number; it is a **distribution**, because the same request takes different times (a garbage-collection pause, a cache miss, a retransmitted packet, a noisy neighbour). **The mean hides the pain.** Use percentiles:

| Percentile | Meaning |
|---|---|
| **p50 (median)** | Half of requests are faster than this; typical experience |
| **p95** | 1 in 20 requests is slower |
| **p99** | 1 in 100 is slower |
| **p99.9** | 1 in 1000 is slower |

```mermaid
xychart-beta
    title "Response time distribution (illustrative): a long tail"
    x-axis "Percentile" [p10, p25, p50, p75, p90, p95, p99, p99.9]
    y-axis "Response time (ms)" 0 --> 1200
    bar [12, 15, 20, 30, 55, 110, 480, 1100]
```

**Why the tail matters more than you think.** The slowest requests often belong to your most valuable users (those with the most data, such as the biggest accounts), and they dominate perceived quality. Worse, **tail latency amplifies with fan-out**: if one user request must wait for 100 backend calls and each backend is slow 1% of the time, then the chance that *at least one* call is slow is `1 - 0.99^100 ≈ 63%`. A service that looks fine at the median is slow for most users whenever it touches many dependencies (this is the argument of Dean and Barroso's paper *The Tail at Scale*). That is why serious systems set targets such as "p99 under 300 ms" in **service level objectives (SLOs)**, and use techniques such as hedged requests and timeouts to tame the tail.

A queueing fact worth keeping in mind is **Little's Law**: the average number of items in a stable system `L` equals the arrival rate `λ` times the average time each spends in the system `W`:

```
L = λ × W
```

If your service handles 2,000 requests/s and each takes 50 ms on average, there are on average `2000 × 0.05 = 100` requests in flight, which sizes your thread pool or connection limit. And because of queueing, response time grows sharply as utilisation nears 100%: a server at 90% utilisation has much worse waiting times than one at 60%, which is why you provision headroom instead of running hot.

**Measure honestly.** Measure on the client side (a slow server that cannot accept new requests looks fast from its own logs), measure under realistic load, and generate load **independently of response time** (a test client that waits for each reply before sending the next hides queueing, a flaw known as *coordinated omission*).

### 2.3 Approaches to scaling

```mermaid
flowchart LR
    V["Vertical scaling (scale up): a bigger machine"] --> VP["Simple, no distribution needed, but has a ceiling and is a single point of failure"]
    H["Horizontal scaling (scale out): more machines"] --> HP["Near-unlimited and fault tolerant, but adds distributed-systems complexity"]
    H --> SN["Shared-nothing: each node has its own CPU, memory and disk"]
```

There is **no magic scaling sauce**: an architecture that handles 10,000 requests/s is rarely the one that handles 1,000,000. Each order of magnitude of growth tends to force a rethink. Two pragmatic rules:

1. **Keep it on one machine as long as you honestly can.** A single modern server with a good database handles a surprising amount, and distribution is a tax you pay in complexity forever.
2. **Stateless services scale out easily; state is the hard part.** Put state in a small number of well-understood places (a database, a cache, a queue), and keep application servers stateless so you can add and remove them freely.

## 3. Maintainability: most of the cost is after launch

The majority of software's lifetime cost is not the initial build but the ongoing work: fixing bugs, keeping it running, adapting it to new requirements, paying down technical debt. Maintainability has three parts:

- **Operability**: make life easy for operations. Good monitoring, sensible defaults, no surprises, the ability to restart a node without drama, documentation of runbooks.
- **Simplicity**: manage complexity. A big ball of mud slows every change. The main tool is **abstraction**: hide detail behind a clean interface (the subject of the software-philosophy post on this blog).
- **Evolvability**: make change easy. Agile practices, tests and refactoring, and architectures that localise change, are all aimed at this.

The thread connecting all three: **design for the person who has to change this at 2 a.m. in a year**, who may be you.

## 4. The vocabulary of distributed trade-offs

Once a system spans more than one machine, you inherit a set of trade-offs that no framework can hide. You need the words to discuss them.

### 4.1 Why distribute at all

Reasons to use many machines: **scalability** (more load than one box handles), **fault tolerance and availability** (survive a machine dying), **latency** (put data near users on different continents), and **isolation** (separate teams or failure domains). Every one of them costs you something, because machines communicate over a network that is **unreliable, with unbounded delay, and with no shared clock.** Messages can be lost, duplicated, reordered or delayed; a node that is slow looks exactly like a node that is dead; and two nodes' clocks disagree. Almost all of distributed systems is dealing with those three facts.

### 4.2 The CAP theorem, stated carefully

CAP is the most quoted and most misquoted result. Gilbert and Lynch proved that a distributed data store cannot simultaneously guarantee all three of:

- **Consistency (C)**: every read sees the most recent write, as if there were a single copy (strictly: *linearizability*).
- **Availability (A)**: every request to a non-failing node gets a (non-error) response.
- **Partition tolerance (P)**: the system keeps operating when the network splits nodes into groups that cannot talk to each other.

Partitions are not optional: networks do fail, so you do not get to "choose" away P. The real statement is: **when a partition happens, you must choose between consistency and availability.**

```mermaid
flowchart TD
    P["Network partition: node A cannot reach node B"] --> Q{"A client writes to A. What should B do for reads?"}
    Q -- "Refuse until the partition heals" --> CP["CP: stays consistent, gives up availability (returns errors/timeouts)"]
    Q -- "Answer with what it has" --> AP["AP: stays available, may return stale data (reconcile later)"]
```

CAP says nothing about the normal case, where there is no partition. **PACELC** (Daniel Abadi) extends it: if there is a **P**artition, choose **A** or **C**; **E**lse, choose **L**atency or **C**onsistency. Even without failures, getting stronger consistency means coordinating between replicas, which costs time. That is the more day-to-day trade-off.

Note the narrow meaning of "C" in CAP (linearizability). It is *not* the "C" in ACID, which means a transaction leaves the database in a valid state according to its invariants.

### 4.3 A ladder of consistency models

"Consistent" covers a spectrum, from strongest (and most expensive) to weakest (and cheapest):

| Model | What it promises | Cost |
|---|---|---|
| **Linearizability** | Behaves as if there is one copy and operations are atomic and ordered by real time | Highest latency; needs coordination |
| **Sequential / causal** | All see operations in an order consistent with cause and effect (causal) | Lower; no global clock needed |
| **Read-your-writes** | After you write, your own reads reflect it | Cheap and often enough for users |
| **Monotonic reads** | You never see time go backwards | Cheap |
| **Eventual consistency** | If writes stop, replicas converge | Cheapest; the application must tolerate stale reads and conflicts |

A useful rule: **use the weakest model that keeps your application correct.** A "like" counter can be eventually consistent; a bank balance and a seat reservation cannot.

### 4.4 ACID and BASE

Relational databases offer **ACID** transactions: **A**tomicity (all or nothing), **C**onsistency (invariants hold), **I**solation (concurrent transactions do not interfere, to some degree), **D**urability (committed data survives crashes). Many distributed stores relax these for scale and availability, summarised as **BASE**: **B**asically **A**vailable, **S**oft state, **E**ventually consistent. The honest framing is not "ACID good, BASE bad" but "which guarantees does each part of *my* system actually need, and what is the cost of providing them across machines?"

## 5. Architectural styles and the forces behind them

An architectural style is a recurring answer to the question *how should the parts be arranged?* The right one depends on forces, not fashion.

```mermaid
flowchart LR
    M["Monolith: one deployable unit"] --> MM["Modular monolith: one deployable, strict internal module boundaries"]
    MM --> MS["Microservices: many independently deployable services"]
    MS --> EDA["Event-driven: services communicate through events and queues"]
```

| Style | Strengths | Costs | Fits when |
|---|---|---|---|
| **Monolith** | Simple to develop, test, deploy and debug; in-process calls are fast and transactional | One failure domain; deploys are all-or-nothing; can become a tangle | Small teams, early products, unstable requirements |
| **Modular monolith** | Keeps a single deployment but enforces module boundaries (clean seams to split later) | Needs discipline to keep boundaries real | Most products, for longer than people expect |
| **Microservices** | Independent deploy and scaling; team autonomy; fault isolation; technology freedom | Network calls everywhere, distributed transactions, much more operational overhead, hard to debug | Many teams, stable domain boundaries, genuine scaling or independence needs |
| **Event-driven** | Loose coupling; natural audit log; absorbs bursts; easy to add consumers | Eventual consistency; ordering and duplicate delivery; harder to trace | Workflows reacting to facts; integration between systems |

The mature position is that **microservices are an organisational scaling technique**, not a performance technique. They exist so many teams can ship independently. Adopting them with five engineers trades a simple problem for a hard one.

**Conway's Law** explains why: *organisations design systems that mirror their communication structure.* If three teams own three services, you will get three services, with boundaries where the teams' communication is thin. The practical corollary is the **inverse Conway manoeuvre**: shape the teams to produce the architecture you want, and draw service boundaries around **business capabilities** (the subject of domain-driven design, covered later in this series), not around technical layers.

Two measures guide any decomposition:

- **Cohesion**: things that change together should live together.
- **Coupling**: parts that must change together should be as few and as explicit as possible.

High cohesion inside a module and low coupling between modules is the same principle as deep modules and information hiding, applied at system scale.

## 6. Back-of-the-envelope estimation

Before drawing boxes, estimate. Rough numbers tell you whether a design is plausible, which resources it stresses, and whether you need one machine or a thousand. The skill is to compute quickly, round aggressively, and keep units straight.

### 6.1 Latency numbers worth knowing

These are the well-known "latency numbers every programmer should know", popularised by Jeff Dean and Peter Norvig. They are **orders of magnitude** (real values vary by hardware and year), and the ratios are the lesson:

| Operation | Approximate time |
|---|---|
| L1 cache reference | 0.5 ns |
| Branch mispredict | 5 ns |
| Mutex lock/unlock | 25 ns |
| Main memory reference | 100 ns |
| Compress 1 KB | a few µs |
| Send 1 KB over a 1 Gbps network | ~10 µs |
| Read 1 MB sequentially from memory | ~250 µs |
| Round trip within the same datacenter | ~500 µs |
| SSD random read | ~100-150 µs |
| Read 1 MB sequentially from SSD | ~1 ms |
| Disk seek (spinning disk) | ~10 ms |
| Round trip across continents | ~150 ms |

The lessons: memory is ~1000x faster than SSD for random access and ~100,000x faster than a spinning-disk seek; a network hop inside a datacenter costs as much as thousands of memory references; and a cross-continent call dwarfs everything. That is why caching, batching and locality dominate performance work.

### 6.2 A worked example: a URL shortener

Requirement: users submit long URLs and get short links; visiting a short link redirects. Assume **100 million new URLs per month** and a **read:write ratio of 100:1**.

```
Writes:  100,000,000 / (30 days x 86,400 s)  ≈  100M / 2.6M  ≈ 40 writes/s
Reads:   40 x 100  =  4,000 reads/s average   (peak maybe 3x: ~12,000/s)

Storage: assume ~500 bytes per record (long URL + short key + metadata)
         100M x 500 B  =  50 GB per month   ->   ~3 TB over 5 years

Short key length: base62 (a-z, A-Z, 0-9). 62^7 ≈ 3.5 trillion unique keys.
         At 100M/month for 5 years = 6 billion URLs, so 7 characters is plenty.

Bandwidth (reads): 12,000/s x ~500 B ≈ 6 MB/s: trivial.
Cache: the hot ~20% of URLs get ~80% of reads. Caching 20% of one day's reads:
         4,000 x 86,400 = 345M reads/day x 500 B = ~170 GB/day; 20% = ~35 GB, which fits in one cache node.
```

What the estimate told us before any design work: write volume is tiny, read volume is modest, the dataset is small (terabytes), and a single well-indexed database plus a cache can carry it initially. We should *not* start with a sharded cluster. The interesting problems are **generating unique keys without collisions** and **low-latency redirects**, not raw scale.

## 7. A framework for a design discussion

Whether you are in an interview, a design review or planning a real service, the same sequence keeps you honest. It mirrors the *Design, Build, Run* model.

```mermaid
flowchart TD
    A["1. Clarify requirements: functional and non-functional (scale, latency, consistency, availability)"] --> B["2. Estimate: traffic, storage, bandwidth"]
    B --> C["3. Define the API and the core data model"]
    C --> D["4. Sketch a high-level design: components and data flow"]
    D --> E["5. Deep-dive the hard parts: data partitioning, consistency, hot spots"]
    E --> F["6. Find bottlenecks and failure modes: what breaks first? what is the blast radius?"]
    F --> G["7. Plan to operate it: metrics, alerts, rollouts, capacity"]
    G -.->|"learn from incidents"| A
```

Applied to the URL shortener, the high-level design that falls out is small:

```mermaid
flowchart LR
    U["Client"] --> LB["Load balancer"]
    LB --> API1["Stateless API server"]
    LB --> API2["Stateless API server"]
    API1 --> C["Cache (hot short keys)"]
    API2 --> C
    C --> DB[("Database: key, long_url, created_at")]
    API1 --> KG["Key generator: unique IDs, base62-encoded"]
    API2 --> KG
```

The **deep dive** is where the value is. How do you generate unique short keys across multiple API servers? Options: a counter in the database (simple, but a single point of contention), pre-allocated ranges of IDs per server (fast, no coordination per request), or random keys with a collision check (needs a retry loop and the unique-key constraint of the database). Each has a different failure mode, and naming them and choosing deliberately is exactly what a senior discussion looks like. The same habit (name the deciding variables, state the trade-off, pick, and say what would change your mind) applies to every system in the rest of this series.

## 8. Principles to carry forward

1. **Start from requirements and numbers**, not from technology.
2. **Describe load and measure percentiles**; the average lies.
3. **Assume faults are normal** and design the failure paths first.
4. **Prefer the weakest consistency that keeps the application correct.**
5. **Keep it simple and on one machine until measurement says otherwise**; distribution is a permanent tax.
6. **Draw boundaries around business capabilities**, and remember Conway's Law.
7. **Make state the explicit, small, well-understood part** of the system.
8. **Design to operate**: observability and rollback are features, not extras.

## What comes next

The next parts of the series: **design patterns in practice** (the Gang of Four's creational, structural and behavioural patterns, and which still earn their keep), **data storage and replication**, **partitioning, transactions and consensus**, **microservice patterns** (domain-driven design, sagas, the outbox, CQRS and event sourcing), and **resilience and observability**.

## Sources and further reading

- Martin Kleppmann, *Designing Data-Intensive Applications* (chapters 1, 5 to 9 for this series).
- Erich Gamma, Richard Helm, Ralph Johnson, John Vlissides, *Design Patterns: Elements of Reusable Object-Oriented Software*.
- Microservices Design and Architecture guide: <https://nitinkc.github.io/Microservices-Design-Architecture/>
- Jeffrey Dean and Luiz André Barroso, *The Tail at Scale* (Communications of the ACM, 2013).
- Seth Gilbert and Nancy Lynch, *Brewer's Conjecture and the Feasibility of Consistent, Available, Partition-Tolerant Web Services*; Daniel Abadi, *Consistency Tradeoffs in Modern Distributed Database System Design* (PACELC).

## Quiz

```quiz
{"q": "What is the difference between a fault and a failure?", "options": ["They are the same thing", "A fault is one component deviating from its spec; a failure is the whole system no longer providing the service", "A failure is caused only by hardware", "A fault is always caused by humans"], "answer": 1, "why": "Fault tolerance means containing faults so they do not become failures. You cannot prevent all faults, so you design for them."}
```

```quiz
{"q": "Three services in series each have 99.9% availability. Roughly what availability can the whole chain offer?", "options": ["99.9%", "99.99%", "About 99.7%", "100%"], "answer": 2, "why": "Availabilities of serial dependencies multiply: 0.999^3 ≈ 0.997. Redundancy in parallel raises availability; serial dependencies lower it."}
```

```quiz
{"q": "Why is the mean response time a poor summary of user experience?", "options": ["It is hard to compute", "Response times have a long-tailed distribution, so the mean hides the slow requests that many users actually hit", "It is always equal to the median", "It ignores throughput"], "answer": 1, "why": "Use percentiles (p50, p95, p99). The tail matters, and it amplifies when a request fans out to many backends."}
```

```quiz
{"q": "A request calls 100 backends in parallel and each is slow 1% of the time. About how often is the request slow?", "options": ["1%", "10%", "About 63%", "100%"], "answer": 2, "why": "1 - 0.99^100 ≈ 0.63. Tail latency amplifies with fan-out, which is why p99 targets matter for services with many dependencies."}
```

```quiz
{"q": "Little's Law says L = λ × W. A service handles 2,000 requests/s at 50 ms each on average. How many requests are in flight on average?", "options": ["10", "100", "1,000", "40,000"], "answer": 1, "why": "2000 × 0.05 = 100. This sizes thread pools and connection limits."}
```

```quiz
{"q": "In the home-timeline example, why is a hybrid fan-out approach used?", "options": ["Fan-out on write is always best", "Fan-out on write is cheap for ordinary users but a celebrity's tweet would require millions of cache writes, so their tweets are merged at read time", "Fan-out on read is always best", "To avoid using a cache"], "answer": 1, "why": "The right design depends on the distribution of load, not just its average. Celebrities are the heavy tail of the follower distribution."}
```

```quiz
{"q": "What does CAP actually say about a partition?", "options": ["You can have all three of C, A and P", "During a network partition you must choose between consistency and availability", "Partitions never happen in practice", "Consistency and partition tolerance can be ignored"], "answer": 1, "why": "Partitions are a fact of networks, so P is not optional. The choice is between returning errors (consistent) and returning possibly stale data (available)."}
```

```quiz
{"q": "What does PACELC add to CAP?", "options": ["A fourth guarantee called durability", "Even when there is no partition (Else), there is a trade-off between Latency and Consistency", "A rule that partitions are impossible", "A definition of ACID"], "answer": 1, "why": "Stronger consistency needs coordination between replicas, which costs time even in the healthy case."}
```

```quiz
{"q": "Which statement about microservices matches the mature view in this post?", "options": ["They are mainly a performance optimisation", "They are an organisational scaling technique that let many teams deploy independently, at the cost of distributed-systems complexity", "Every system should start as microservices", "They remove the need for monitoring"], "answer": 1, "why": "With a small team and unstable boundaries, a (modular) monolith is usually the better start. Microservices pay off with many teams and stable domain boundaries."}
```

```quiz
{"q": "What does Conway's Law say?", "options": ["Systems should have exactly seven components", "Organisations design systems that mirror their own communication structure", "Latency doubles every year", "Databases should be normalised"], "answer": 1, "why": "Service boundaries tend to appear where team boundaries are. The inverse Conway manoeuvre shapes teams to produce the architecture you want."}
```

```quiz
{"q": "For the URL shortener estimate (100M new URLs per month), about how many writes per second is that?", "options": ["About 4", "About 40", "About 4,000", "About 400,000"], "answer": 1, "why": "100M / (30 × 86,400 s) ≈ 38, so about 40 writes per second. Reads at 100:1 are about 4,000/s. A single database plus a cache is a sensible start."}
```

```quiz
{"q": "Which is the best first step in a system-design discussion?", "options": ["Choose a database", "Clarify functional and non-functional requirements and estimate the load", "Draw a Kubernetes cluster", "Pick the programming language"], "answer": 1, "why": "Requirements and numbers decide which problems are real. Technology choices come after."}
```
