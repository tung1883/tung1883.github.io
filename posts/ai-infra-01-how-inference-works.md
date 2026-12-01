A large language model is, mechanically, a function that takes a sequence of integers (tokens) and returns a probability distribution over the next one. Everything else you see, from chat to code completion to autonomous agents, is machinery built around that single function call, repeated thousands of times.

This series is about that machinery in three layers, from the bottom up:

1. **The inference engine**: how a single model actually executes on a GPU, and why it is shaped the way it is (this post and the next).
2. **Serving infrastructure**: how you turn an engine into a reliable, affordable service that many users share (batching, scheduling, parallelism across GPUs, autoscaling, cost).
3. **The agent harness**: the program wrapped around the model that gives it tools, memory, a loop and guardrails, and the evaluation and observability needed to trust it.

This first post gives you the foundation: how text becomes tokens, what happens inside one forward pass, why generation has two very different phases, how to calculate (not guess) the memory and speed limits of a given model and GPU, and how sampling turns scores into text. The arithmetic is simple, and it is the same arithmetic engineers use to decide what hardware to buy. A quiz closes the post.

## 1. From text to tokens

Models do not read characters or words. A **tokenizer** splits text into **tokens**: pieces from a fixed vocabulary of typically 32,000 to 200,000 entries. Most modern tokenizers use **byte-pair encoding (BPE)** or a close relative: start from individual bytes, repeatedly merge the most frequent adjacent pair into a new token, until the vocabulary reaches the target size.

```mermaid
flowchart LR
    T["'Unbelievably fast inference'"] --> TOK["Tokenizer (BPE)"]
    TOK --> P["['Un', 'believ', 'ably', ' fast', ' inference']"]
    P --> IDS["[3118, 29142, 2606, 5409, 49669]"]
    IDS --> M["Model: embeddings, transformer layers, logits"]
```

The consequences are practical:

- **A token is not a word.** For English prose a common rule of thumb is about 0.75 words per token (roughly 4 characters), but code, numbers, rare words and many non-English languages split into many more tokens. Always count tokens with the model's own tokenizer.
- **Cost and limits are measured in tokens.** The **context window** (maximum tokens the model can attend to, prompt plus output) and the price you pay are both in tokens.
- **Quirks follow from tokenization.** Models are worse at counting letters in a word or doing digit arithmetic partly because those operations cross token boundaries.

## 2. One forward pass, step by step

Most current LLMs are **decoder-only transformers**. The input tokens flow through a stack of identical layers, and the last position's output becomes the next-token distribution.

```mermaid
flowchart TB
    TOK["Token ids: [t1, t2, ..., tn]"] --> EMB["Embedding lookup: each id becomes a vector of size d_model"]
    EMB --> L1["Layer 1"]
    L1 --> L2["Layer 2"]
    L2 --> DOTS["..."]
    DOTS --> LN["Layer N"]
    LN --> NORM["Final normalisation"]
    NORM --> HEAD["Output projection (unembedding): vector to a score for every vocabulary token"]
    HEAD --> SM["Softmax: scores to probabilities"]
    SM --> SAMPLE["Sample or pick the next token"]
    subgraph Layer["Inside one layer"]
        direction TB
        X["Input x"] --> N1["Normalise"]
        N1 --> ATT["Self-attention"]
        ATT --> ADD1["Add residual: x + attention output"]
        ADD1 --> N2["Normalise"]
        N2 --> MLP["Feed-forward network (MLP)"]
        MLP --> ADD2["Add residual"]
    end
```

Four building blocks do all the work:

1. **Embeddings.** A table of shape `vocab × d_model` turns each token id into a vector (typical `d_model` values are 2,048 to 16,384).
2. **Self-attention.** Lets each position gather information from earlier positions (section 3).
3. **MLP (feed-forward network).** Two or three matrix multiplications with a non-linearity, applied to each position independently. It usually holds about two thirds of a layer's parameters.
4. **Residual connections and normalisation.** Each sub-block *adds* its output to its input (`x + f(x)`) and normalises (LayerNorm or RMSNorm), which keeps deep stacks trainable and stable.

### 2.1 Counting parameters

You can estimate model size on the back of an envelope. For a classic layer with hidden size `d`: attention uses four `d × d` matrices (queries, keys, values, output) ≈ `4d²` parameters, and an MLP with a 4x expansion uses `d × 4d` twice ≈ `8d²`. So a layer is about `12d²` parameters, and a model with `L` layers is about:

```
parameters ≈ 12 · L · d²   (plus the embedding tables)
```

For `d = 4096` and `L = 32`: `12 × 32 × 4096² ≈ 6.4 × 10⁹`, and the embeddings and architecture details bring a "7B" model to about 6.7 billion. The exact count varies with the MLP design and attention variant, but the estimate is good to within about 10%.

**Memory for weights** is then parameters times bytes per parameter:

| Precision | Bytes/param | 7B model | 70B model |
|---|---|---|---|
| FP32 | 4 | 28 GB | 280 GB |
| FP16 / BF16 | 2 | 14 GB | 140 GB |
| INT8 | 1 | 7 GB | 70 GB |
| INT4 | 0.5 | 3.5 GB | 35 GB |

This is why quantization (storing weights in fewer bits) is a first-class tool: it directly cuts memory and, as we will see, speed-limiting memory traffic.

## 3. Attention and the KV cache

Attention is the one operation where positions interact. For each token position, the model computes three vectors by multiplying the hidden state with learned matrices: a **query** (Q, "what am I looking for?"), a **key** (K, "what do I contain?") and a **value** (V, "what do I contribute if selected?"). The output for a position is a weighted average of the values of all positions it may look at, with weights from how well its query matches each key:

```
Attention(Q, K, V) = softmax( Q Kᵀ / √d_head ) · V
```

In a **decoder** the attention is **causal**: position `i` may only look at positions `≤ i` (it cannot see the future), enforced by a mask. Models use many **heads** in parallel (each with its own `d_head`, commonly 64 or 128), so different heads can specialise in different relationships.

```mermaid
flowchart LR
    H["Hidden states (n positions)"] --> WQ["x W_Q = Q"]
    H --> WK["x W_K = K"]
    H --> WV["x W_V = V"]
    WQ --> S["scores = Q Kᵀ / √d_head (n x n)"]
    WK --> S
    S --> MASK["causal mask: block future positions"]
    MASK --> SMX["softmax per row"]
    SMX --> OUT["scores x V = output"]
    WV --> OUT
```

### 3.1 Why a cache exists

Processing a prompt of `n` tokens computes Q, K and V for all `n` positions, and the score matrix is `n × n`: cost grows with `n²`. Now generate the next token. Positions `1..n` have not changed, so their **keys and values** are exactly what they were a moment ago. Only the new token needs fresh Q, K and V, and its query attends over the stored keys and values of the past.

So we **cache every past token's K and V** (the **KV cache**), and each new token costs work proportional to `n` (one query against `n` keys) rather than `n²`:

```mermaid
sequenceDiagram
    participant E as Engine
    participant C as KV cache (GPU memory)
    E->>C: Prefill: compute K,V for all n prompt tokens and store them
    E-->>E: Predict token n+1
    loop For each new token
        E->>C: Read all stored K,V (n entries)
        E->>E: Compute Q,K,V for the new token only
        E->>C: Append the new K,V
        E-->>E: Predict the next token
    end
```

The cache turns generation from quadratic to linear in sequence length, at the price of **memory that grows with every token of every active conversation**. That memory, not raw compute, is what limits how many users one GPU can serve.

### 3.2 How big is the KV cache?

For each token, each layer stores one key vector and one value vector per KV head:

```
KV bytes per token = 2 (K and V) × layers × kv_heads × head_dim × bytes_per_value
```

Worked examples at 16-bit precision (2 bytes):

| Model (approx. architecture) | Layers | KV heads | head_dim | KV per token | 4,096-token context |
|---|---|---|---|---|---|
| 7B, full multi-head attention (32 heads) | 32 | 32 | 128 | 2×32×32×128×2 = 524,288 B ≈ **0.5 MB** | ≈ 2 GB |
| 8B, grouped-query attention (8 KV heads) | 32 | 8 | 128 | 2×32×8×128×2 = 131,072 B = **128 KiB** | ≈ 0.5 GB |
| 70B, grouped-query attention (8 KV heads) | 80 | 8 | 128 | 2×80×8×128×2 = 327,680 B = **320 KiB** | ≈ 1.25 GB |

Look at the row for the 7B model: *one* 4,096-token conversation needs 2 GB of cache, and a long 128,000-token context needs 64 GB, more than the model's own weights. This is why architectures changed. **Multi-query attention (MQA)** shares one K/V across all query heads; **grouped-query attention (GQA)** shares each K/V among a group of query heads. Both shrink the cache dramatically (the second row is 4x smaller than the first) with little quality loss, which is why most recent open models use GQA. Other levers are quantizing the cache to 8 or 4 bits, and sliding-window or compressed-attention variants.

## 4. Two phases: prefill and decode

Generation has two phases with opposite performance characteristics, and nearly every optimisation in the next posts is about one or the other.

```mermaid
sequenceDiagram
    participant U as User
    participant G as GPU
    U->>G: Prompt of n tokens
    Note over G: PREFILL: all n tokens processed in parallel (big matrix multiplies)
    G-->>U: First output token (time to first token, TTFT)
    loop Until stop token or limit
        Note over G: DECODE: one token per step, reading all weights and the KV cache
        G-->>U: Next token (time per output token, TPOT)
    end
```

| | **Prefill** | **Decode** |
|---|---|---|
| Work | Process `n` prompt tokens at once | Produce 1 token per step per sequence |
| Parallelism | Huge: `n` tokens × all weights | Tiny: a single token's vector |
| Bound by | **Compute** (FLOPs) | **Memory bandwidth** |
| User-visible metric | **TTFT** (time to first token) | **TPOT** or inter-token latency; tokens/s |
| Scales with | Prompt length (and quadratically in attention) | Number of generated tokens |

The key question is why decode is so different, and the answer is a calculation you can do yourself.

## 5. The roofline: compute-bound versus memory-bound

A GPU has two ceilings: how fast it can do arithmetic (**peak FLOP/s**) and how fast it can read memory (**peak bandwidth**, bytes/s). A computation's **arithmetic intensity** is the number of floating-point operations it performs per byte it moves from memory:

```
arithmetic intensity = FLOPs / bytes moved
```

If intensity is high, the GPU's arithmetic units are the bottleneck (**compute-bound**). If it is low, the units wait for data (**memory-bound**). The crossover point is the hardware's **ridge point** = peak FLOP/s ÷ peak bytes/s.

Using published figures for two common data-center GPUs (dense BF16, no sparsity; check the vendor datasheet for the exact part you use):

| GPU | Peak BF16 | HBM bandwidth | Ridge point |
|---|---|---|---|
| NVIDIA A100 80GB | ~312 TFLOP/s | ~2.0 TB/s | ~150 FLOP/byte |
| NVIDIA H100 SXM | ~989 TFLOP/s | ~3.35 TB/s | ~295 FLOP/byte |

Now compute the intensity of decoding. To produce one token, the model multiplies a vector by every weight matrix. Each parameter is used for one multiply and one add (2 FLOPs) and must be read from memory (2 bytes in FP16):

```
decode, batch size 1:   2 FLOPs / 2 bytes  =  1 FLOP per byte
```

One FLOP per byte against a ridge point of 150 to 300. **Decode at batch size 1 uses well under 1% of the GPU's arithmetic capacity**; it is entirely limited by how fast the weights stream out of memory. This gives a hard upper bound on speed:

```
max tokens/s  ≈  memory bandwidth / bytes of weights read per token
```

| Setup | Weights read per token | Bandwidth | Upper bound |
|---|---|---|---|
| 7B FP16 on A100 | 14 GB | 2.0 TB/s | ≈ 143 tokens/s |
| 7B FP16 on H100 | 14 GB | 3.35 TB/s | ≈ 240 tokens/s |
| 7B INT4 on H100 | 3.5 GB | 3.35 TB/s | ≈ 950 tokens/s |
| 70B FP16 (needs 2+ GPUs) | 140 GB total | 3.35 TB/s per GPU | each GPU streams its shard in parallel |

Real engines reach a fraction of these bounds (the KV cache must be read too, there are kernel overheads, and bandwidth is never fully achieved), but they are the right mental model: **at small batch sizes, token speed ≈ bandwidth ÷ model size.** It also explains why quantization speeds up decoding almost in proportion to the bit reduction: fewer bytes to move per token.

### 5.1 Batching is the lever

The weights read per step are the same whether you decode one sequence or many. If you decode `B` sequences in the same step, each weight, once loaded, is used `B` times:

```
decode, batch size B:   2B FLOPs / 2 bytes  =  B FLOPs per byte
```

```mermaid
xychart-beta
    title "Decode throughput vs batch size (illustrative shape)"
    x-axis "Batch size" [1, 2, 4, 8, 16, 32, 64, 128, 256]
    y-axis "Tokens per second (relative)" 0 --> 100
    line [3, 6, 12, 24, 47, 80, 95, 98, 99]
```

Throughput rises almost linearly with batch size while memory-bound, then flattens as the GPU becomes compute-bound (around the ridge point, or earlier once KV-cache traffic is included). That is the economic core of LLM serving: **batch as many requests together as memory allows**, because the marginal cost of an extra sequence in a step is small. The catch is the KV cache: each extra sequence needs its own cache in GPU memory, so memory capacity caps the batch (section 6). The next post covers *continuous batching* and *paged attention*, which are the engineering that makes this work in practice.

Prefill is the opposite: processing `n` prompt tokens is like decoding with an effective batch of `n`, so it is compute-bound, which is why a long prompt takes noticeable time (high TTFT) but then tokens stream at memory speed.

## 6. Capacity planning: how many users per GPU?

Put the pieces together with a concrete budget. An 80 GB GPU serving a 7B model in FP16 with full multi-head attention (0.5 MB of KV per token):

```
Total GPU memory                          80 GB
 - model weights (7B x 2 bytes)           14 GB
 - activations / runtime overhead (~10%)  ~8 GB
 = memory left for the KV cache           ~58 GB

KV cache capacity = 58 GB / 0.5 MB per token ≈ 116,000 tokens in flight

If each conversation averages 2,000 tokens of context:
   concurrent sequences ≈ 116,000 / 2,000 ≈ 58
```

Now swap in the 8B GQA model (128 KiB per token): the same 58 GB holds about `58 GB / 128 KiB ≈ 450,000` tokens, nearly four times as many concurrent sequences, with a larger batch and therefore much better throughput per GPU. And quantizing the KV cache to 8 bits doubles it again. **Architecture choices (GQA) and precision choices (quantization) translate directly into cost per token served.** This is the calculation behind real hardware purchases and why "can this model serve our traffic?" is answerable with a spreadsheet.

## 7. From scores to text: sampling

The model outputs a vector of **logits**: one raw score per vocabulary token. **Softmax** turns them into probabilities:

```
p(token i) = exp(z_i / T) / Σ_j exp(z_j / T)
```

where `T` is the **temperature**. Choosing the next token from `p` is the **decoding strategy**:

| Strategy | How it works | Effect |
|---|---|---|
| **Greedy** | Always take the highest-probability token | Deterministic, can be repetitive |
| **Temperature** | Divide logits by `T` before softmax: `T < 1` sharpens, `T > 1` flattens | Controls randomness |
| **Top-k** | Keep only the `k` most likely tokens, renormalise, sample | Cuts off the long tail |
| **Top-p (nucleus)** | Keep the smallest set of tokens whose cumulative probability ≥ `p`, sample | Adapts the cutoff to the distribution's shape |
| **Beam search** | Track several candidate sequences | Used mainly for translation-like tasks |

A minimal implementation shows how little code this is:

```python
import numpy as np

def sample(logits: np.ndarray, temperature=0.8, top_k=50, top_p=0.95, rng=np.random.default_rng()):
    if temperature == 0:                       # greedy
        return int(np.argmax(logits))
    logits = logits / temperature
    # top-k: mask everything below the k-th largest logit
    if top_k and top_k < logits.size:
        kth = np.partition(logits, -top_k)[-top_k]
        logits = np.where(logits < kth, -np.inf, logits)
    # softmax (subtract the max for numerical stability)
    probs = np.exp(logits - logits.max())
    probs /= probs.sum()
    # top-p: smallest set of tokens whose probability mass reaches top_p
    order = np.argsort(-probs)
    cum = np.cumsum(probs[order])
    keep = order[: int(np.searchsorted(cum, top_p)) + 1]
    mask = np.zeros_like(probs); mask[keep] = probs[keep]
    mask /= mask.sum()
    return int(rng.choice(probs.size, p=mask))
```

Two practical notes. First, even at `temperature = 0` real serving stacks are **not always bit-for-bit deterministic**: floating-point addition is not associative, and different batch compositions or kernel choices change the order of operations, which can flip a near-tie. If you need reproducibility, you need a pinned engine version, fixed batch behaviour and seeds, and still should not assume it. Second, the engine can return **log-probabilities** of tokens, which are useful for confidence estimates, for evaluation, and for the speculative-decoding trick in the next post.

## 8. The whole generation loop

Putting the pieces together, this is what an engine does for one request (simplified pseudocode):

```python
def generate(model, tokenizer, prompt, max_new_tokens, stop_tokens):
    ids = tokenizer.encode(prompt)                       # text -> token ids
    kv = KVCache()                                       # empty cache for this sequence

    # PREFILL: one big parallel pass over the whole prompt; fills the cache.
    logits = model.forward(ids, kv)                      # logits for the LAST position only are needed
    next_id = sample(logits[-1])

    out = []
    for _ in range(max_new_tokens):                      # DECODE: one token per step
        out.append(next_id)
        if next_id in stop_tokens:
            break
        logits = model.forward([next_id], kv)            # 1 new token; reads weights + whole cache, appends to it
        next_id = sample(logits[-1])

    return tokenizer.decode(out)
```

A production engine does the same thing for *hundreds of sequences at once*, with sequences joining and leaving the batch at every step, GPU memory carved into blocks for caches, and kernels fused for speed. Those are exactly the topics of the next post.

## 9. What to remember

1. A model is a next-token function; generation calls it in a loop, **one token per step**.
2. **Tokens** are the unit of cost and context; count them with the real tokenizer.
3. Parameters ≈ `12 · L · d²`; weight memory = parameters × bytes per parameter.
4. The **KV cache** makes each decode step linear in context length but costs memory per token: `2 × layers × kv_heads × head_dim × bytes`.
5. **Prefill is compute-bound; decode is memory-bound.** At batch size 1, speed ≈ bandwidth ÷ model bytes.
6. **Batching** raises arithmetic intensity (≈ `B` FLOPs per byte), which is why serving is about batching as many sequences as memory allows.
7. **GQA, quantization and cache compression** are all ways to buy more concurrent sequences per GPU.
8. Sampling turns logits into text; determinism is weaker than people assume.

## What comes next

The next post in this series covers **inference engines**: continuous batching, PagedAttention (how vLLM manages the KV cache like virtual memory), FlashAttention (why attention was rewritten to avoid memory traffic), quantization methods, and speculative decoding. After that: serving infrastructure (parallelism across GPUs, scheduling, autoscaling and cost), and the agent harness (tool loops, context management, evaluation and safety).

## Sources and further reading

- Ashish Vaswani et al., *Attention Is All You Need* (2017); Noam Shazeer, *Fast Transformer Decoding: One Write-Head is All You Need* (multi-query attention, 2019); Joshua Ainslie et al., *GQA* (2023).
- Woosuk Kwon et al., *Efficient Memory Management for Large Language Model Serving with PagedAttention* (the vLLM paper, 2023).
- Tri Dao et al., *FlashAttention* (2022) and follow-ups.
- NVIDIA A100 and H100 datasheets for the compute and bandwidth figures used here.
- Lilian Weng's and Horace He's writing on transformer inference performance, and the "roofline model" literature (Williams, Waterman, Patterson, 2009).

## Quiz

```quiz
{"q": "Roughly how many parameters does a transformer with L layers and hidden size d have (ignoring embeddings)?", "options": ["About L · d", "About 12 · L · d²", "About d³", "About L · log d"], "answer": 1, "why": "Each layer has about 4d² parameters in attention and about 8d² in a 4x-expansion MLP, so roughly 12d² per layer."}
```

```quiz
{"q": "How much memory do the weights of a 7B-parameter model need in FP16?", "options": ["About 3.5 GB", "About 7 GB", "About 14 GB", "About 28 GB"], "answer": 2, "why": "7 billion parameters × 2 bytes = 14 GB. INT4 would be about 3.5 GB and FP32 about 28 GB."}
```

```quiz
{"q": "Why does the KV cache exist?", "options": ["To store the model weights", "To avoid recomputing keys and values for past tokens at every step, making each new token cost linear instead of quadratic in context length", "To speed up the tokenizer", "To store the user's chat history on disk"], "answer": 1, "why": "Past tokens' K and V never change, so they are stored and reused. The price is GPU memory that grows with every token of every active sequence."}
```

```quiz
{"q": "A model has 32 layers, 8 KV heads, head_dim 128 and stores the cache in FP16. How large is the KV cache per token?", "options": ["About 16 KiB", "About 128 KiB", "About 0.5 MB", "About 2 MB"], "answer": 1, "why": "2 (K and V) × 32 × 8 × 128 × 2 bytes = 131,072 bytes = 128 KiB per token."}
```

```quiz
{"q": "Why did grouped-query attention (GQA) become common?", "options": ["It makes the tokenizer faster", "It shares K and V among groups of query heads, shrinking the KV cache with little quality loss", "It removes the softmax", "It makes models deterministic"], "answer": 1, "why": "A smaller cache means more concurrent sequences per GPU and a bigger batch, which directly lowers cost per token."}
```

```quiz
{"q": "Which statement about prefill and decode is correct?", "options": ["Both are memory-bound", "Prefill is typically compute-bound and decode is typically memory-bandwidth-bound", "Prefill is memory-bound and decode is compute-bound", "They have the same bottleneck"], "answer": 1, "why": "Prefill processes many tokens in parallel (high arithmetic intensity). Decode handles one token per sequence per step, so it is limited by streaming the weights from memory."}
```

```quiz
{"q": "At batch size 1, a 7B FP16 model on a GPU with 2.0 TB/s of memory bandwidth can decode at most about how many tokens per second?", "options": ["About 14", "About 143", "About 1,400", "About 14,000"], "answer": 1, "why": "Each token must read ~14 GB of weights: 2.0 TB/s ÷ 14 GB ≈ 143 tokens/s. Real systems reach a fraction of this bound."}
```

```quiz
{"q": "Why does batching increase decode throughput so much?", "options": ["It makes each token cheaper to tokenize", "Weights are read once per step regardless of batch size, so each loaded weight is used for B sequences and arithmetic intensity rises with B", "It reduces the model size", "It removes the KV cache"], "answer": 1, "why": "Memory traffic stays about the same while useful work grows with B, until the GPU becomes compute-bound."}
```

```quiz
{"q": "What typically limits how large the batch can be on a GPU?", "options": ["The number of CPU cores", "GPU memory left for the KV cache after the weights are loaded", "The tokenizer vocabulary", "The speed of the network card only"], "answer": 1, "why": "Each active sequence needs its own cache. Memory capacity, not compute, usually caps concurrency."}
```

```quiz
{"q": "What does lowering the sampling temperature toward 0 do?", "options": ["Makes the distribution flatter and more random", "Sharpens the distribution toward the most likely token, approaching greedy decoding", "Makes the model larger", "Changes the vocabulary"], "answer": 1, "why": "Logits are divided by T before softmax. As T approaches 0 the highest-scoring token dominates."}
```

```quiz
{"q": "Why might outputs differ between two runs even at temperature 0?", "options": ["Temperature 0 is random", "Floating-point addition is not associative and batch composition or kernel choice can change the order of operations, flipping near-ties", "The tokenizer changes", "The model learns between runs"], "answer": 1, "why": "Bit-for-bit determinism needs pinned software, fixed batching and seeds, and still is not guaranteed in general."}
```

```quiz
{"q": "An 80 GB GPU holds 14 GB of weights and ~8 GB of overhead, with a KV cache of 0.5 MB per token. About how many tokens of KV cache fit?", "options": ["About 1,000", "About 12,000", "About 116,000", "About 1,200,000"], "answer": 2, "why": "80 − 14 − 8 = 58 GB; 58 GB / 0.5 MB ≈ 116,000 tokens in flight across all concurrent sequences."}
```
