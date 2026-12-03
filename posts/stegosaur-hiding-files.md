Putting bytes into the low bits of an image takes an afternoon. The difficult questions come after: can someone tell that the file changed, and what happens if they try?

## What Stegosaur does

Stegosaur encrypts a file and hides it inside an image, an audio file or generated text. It has a command line, a terminal app, a desktop app and a Rust library.

1. A key is derived from the passphrase with scrypt.
2. The secret is encrypted with ChaCha20-Poly1305.
3. Reed-Solomon bytes are added for error correction.
4. The key decides which places change.
5. Images and audio use LSB matching (plus or minus one). JPEG uses a syndrome-trellis code on the compressed coefficients.

A wrong passphrase gives the same result as a file with no secret. That is intentional.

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

*Correction, 3 December 2026: the first version of this table showed detector scan times about three times too low. The figures above were measured again.*

## What it does not protect against

- The built-in detectors are classical. A modern machine-learning detector can find more.
- The JPEG detector cannot see payloads below about 20% of capacity.
- Nobody outside has audited it. Do not use it where a failure could cause harm.
- Resizing or recompressing a file destroys the secret.
- A cover that was published before can be compared with your file.

## Try it or help

Code and releases: https://github.com/tung1883/stegosaur

I would especially like test reports from Linux and macOS. There is an open issue for it.
