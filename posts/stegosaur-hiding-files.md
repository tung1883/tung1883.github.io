<p class="post-logo"><img src="../../assets/blog/stegosaur/stegosaur.png" width="104" height="104" alt="Stegosaur logo: a small green stegosaurus"></p>

Putting bytes into the low bits of an image takes an afternoon. The difficult questions come after: can someone tell that the file changed, and what happens if they try?

## What steganography is

Encryption hides what a message says. Steganography hides that there is a message at all: the secret travels inside an ordinary-looking file, the cover.

```mermaid
flowchart LR
  S[Secret file] --> H((Hide))
  C[Cover: picture, audio or text] --> H
  P[Passphrase] --> H
  H --> O[A file that looks like the cover]
```

## The idea: the lowest bit

A colour picture stores three numbers per pixel, each from 0 to 255. Changing a number by one is invisible, so its lowest bit can carry one bit of a secret.

| | Red | Green | Blue |
|---|---|---|---|
| Original pixel | 200 = `1100100`**`0`** | 117 = `0111010`**`1`** | 90 = `0101101`**`0`** |
| Bits to hide | 1 | 1 | 0 |
| New pixel | 201 = `1100100`**`1`** | 117 (already right) | 90 (already right) |

Only the values with the wrong lowest bit change. Stegosaur adds or subtracts one at random ("LSB matching"), which leaves fewer statistical traces than always overwriting the bit.

## Can you see it?

The picture below was generated for this post. Stegosaur hid 6,000 random bytes in the right-hand copy: 5.6% of its colour values changed, none by more than one.

![Two copies of a generated evening landscape, one with 6000 hidden bytes, looking the same](../../assets/blog/stegosaur/before-after.png)

## Where the changes go

Your eyes see no difference, but a program can look for one. If a tool writes its data from the first pixel onwards, the changed area stands out in statistics. Stegosaur uses the passphrase to pick scattered places instead.

![Left: changes packed into the top rows. Right: changes spread over the whole picture](../../assets/blog/stegosaur/where-it-changes.png)

*Each bright dot is a changed value. The right panel is the real difference between the two pictures above. The left panel is a simulation of a tool that writes in order.*

## What Stegosaur does

```mermaid
flowchart TD
  P[Passphrase] -->|scrypt| K[Key]
  S[Secret file] -->|ChaCha20-Poly1305| E[Encrypted data]
  K --> E
  E -->|Reed-Solomon| R[Data that survives some damage]
  K -->|chooses| W[Places in the cover]
  R --> M[Embed]
  W --> M
  C[Cover] --> M
  M --> O[Stego file]
```

Images and audio use LSB matching. JPEG does not store pixels, so Stegosaur changes the compressed coefficients and uses a syndrome-trellis code to spend the changes where they are hardest to notice. A wrong passphrase gives the same result as a file with no secret. That is intentional.

## Two secrets, or many covers

```mermaid
flowchart LR
  subgraph hidden["Hidden layout"]
    A["Passphrase 1"] --> F1["Public file"]
    B["Passphrase 2"] --> F2["Hidden file"]
  end
```

```mermaid
flowchart LR
  subgraph split["Any 2 of 3"]
    X["Secret"] --> C1["Cover 1"]
    X --> C2["Cover 2"]
    X --> C3["Cover 3"]
  end
```

## How someone looks for it

```mermaid
flowchart LR
  O[Suspicious file] --> D["Detectors: chi-square, RS, sample pairs"]
  D --> Sc["Score: how likely something is hidden"]
```

Stegosaur includes these classical detectors, so you can check your own file before sharing it. A low score is a hint, not a guarantee.

## The apps

![Stegosaur desktop app, Hide tab, with sample cover files](../../assets/blog/stegosaur/desktop.png)

![Stegosaur terminal app, Hide tab](../../assets/blog/stegosaur/steg-tui.png)

*Terminal screenshot contributed by [omarelshamy25x](https://github.com/omarelshamy25x).*

## Changing less

For JPEG at 10% of capacity, Stegosaur changes about half as many coefficients as plain matching, and the cost of those changes is about 50 times lower.

## Speed

AMD Ryzen 5 5600H, release build, payload at half of capacity:

| Image size | Capacity | Hide | Recover | Detector scan |
|---|---|---|---|---|
| 1 MP | 343 KB | 112 ms | 93 ms | 31 ms |
| 4 MP | 1.4 MB | 308 ms | 244 ms | 136 ms |
| 8 MP | 2.7 MB | 582 ms | 447 ms | 235 ms |
| 24 MP | 8.2 MB | 2.1 s | 1.8 s | 721 ms |

Run it yourself: `cargo run --release --example bench`.

## What it does not protect against

- The built-in detectors are classical. A modern machine-learning detector can find more.
- The JPEG detector cannot see payloads below about 20% of capacity.
- Nobody outside has audited it. Do not use it where a failure could cause harm.
- Resizing or recompressing a file destroys the secret.
- A cover that was published before can be compared with your file.

## Try it or help

Code and releases: https://github.com/tung1883/stegosaur

Looking for something to work on? See the [open issues](https://github.com/tung1883/stegosaur/issues).
