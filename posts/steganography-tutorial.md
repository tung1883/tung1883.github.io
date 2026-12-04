## Hiding the fact that there is a secret

Encryption scrambles a message. Anyone can see you sent something secret; they just can't read it.

Steganography is the sneakier cousin: the message travels inside something boring, so nobody thinks to ask.

![Encryption compared with steganography](../../assets/blog/steganography-tutorial/1-idea.png)

The boring thing is called the **cover**. Photos and audio make great covers because they are big and full of noise nobody will miss.

## The trick: the lowest bit

A pixel is three numbers (red, green, blue), each from 0 to 255. Red 200 and red 201 look identical. So the last bit of every number is free real estate: set it to whatever your secret needs.

![How one pixel carries three bits](../../assets/blog/steganography-tutorial/2-lowest-bit.png)

Why does nobody notice? Slice a picture into its bits. The high bits hold the picture. The lowest bit is basically static, and in a camera photo it already looks random.

![A picture, its bit 7, bit 3 and bit 0](../../assets/blog/steganography-tutorial/3-bit-planes.png)

A 12 megapixel photo has 36 million of these lowest bits. That is 4.5 MB of room in a photo of your lunch.

## Try it in 25 lines of Python

`pip install pillow`, put a `cat.png` next to the script, and run:

```python
from PIL import Image

def hide(cover, secret, out):
    image = Image.open(cover).convert("RGB")
    data = len(secret).to_bytes(4, "big") + secret
    bits = [(byte >> i) & 1 for byte in data for i in range(7, -1, -1)]
    values = bytearray(image.tobytes())
    assert len(bits) <= len(values), "cover too small"
    for i, bit in enumerate(bits):
        values[i] = (values[i] & ~1) | bit
    Image.frombytes("RGB", image.size, bytes(values)).save(out)  # must be lossless, e.g. PNG

def reveal(path):
    values = Image.open(path).convert("RGB").tobytes()
    def read(start, count):
        return bytes(
            sum((values[(start + b) * 8 + i] & 1) << (7 - i) for i in range(8))
            for b in range(count)
        )
    return read(4, int.from_bytes(read(0, 4), "big"))

hide("cat.png", b"the treats are in the third drawer", "innocent_cat.png")
print(reveal("innocent_cat.png"))
```

Congratulations, you are now a spy. A very catchable one.

## How you get caught

That script makes three classic mistakes.

**It overwrites bits.** Overwriting only ever swaps a value with its partner: 100 with 101, 102 with 103, and so on. Fill enough of the image and each pair of neighbours ends up with nearly equal counts, which natural pictures rarely do. The chi-square test looks for exactly this. RS analysis and sample pairs analysis catch the same habit in other ways.

![Pixel value counts before and after overwriting the lowest bits](../../assets/blog/steganography-tutorial/4-pairs-of-values.png)

The usual fix is **LSB matching**: if a bit is wrong, add or subtract 1 at random instead of overwriting. The pairs stop levelling out.

**It writes from the first pixel onwards.** All the damage sits in one block. Better: let the passphrase choose scattered places.

![Changes packed in the top rows compared with changes spread over the picture](../../assets/blog/steganography-tutorial/7-where-it-changes.png)

*Bright dots are changed values. Left: a simulation of writing in order. Right: a real difference with changes spread by a key.*

**It doesn't encrypt.** Anyone who guesses the method reads your cat treat location.

Also: JPEG, resizing or a chat app that recompresses your picture will wipe those bits. JPEG doesn't store pixels at all, so hiding there means nudging its frequency coefficients, preferably with a **syndrome-trellis code**, a clever way to carry the same bits while changing fewer and less noticeable coefficients.

## So I built stegosaur

[Stegosaur](https://github.com/tung1883/stegosaur) is what happens when you fix all of the above and keep going. It is written in Rust and comes as a command line tool, a terminal app, a desktop app (Windows) and a library.

![The steps stegosaur takes](../../assets/blog/steganography-tutorial/5-pipeline.png)

Here is a real run: 6,000 random bytes hidden in the right-hand picture. 5.6% of its colour values changed, none by more than one.

![Cover and stego picture side by side](../../assets/blog/steganography-tutorial/6-before-after.png)

```
cargo install stegosaur

stegosaur embed photo.png out.png --data secret.pdf
stegosaur extract out.png --out recovered.pdf
stegosaur analyze out.png
```

Covers: PNG, BMP, TIFF, lossless WebP, PPM, JPEG, WAV, FLAC and generated text.

Party tricks:

- two files in one cover under two passphrases, each opening only its own
- split a secret into N shares where any K rebuild it, for when you trust your friends, but not individually
- a built-in snitch: run the detectors on your own file before someone else does

![The desktop app](../../assets/blog/steganography-tutorial/9-desktop.png)

![The terminal app](../../assets/blog/steganography-tutorial/10-terminal.png)

*Terminal screenshot contributed by [omarelshamy25x](https://github.com/omarelshamy25x).*

## Why another steganography tool?

- Many well-known tools stop at "the bits are in". I wanted encryption that is always on, with a memory-hard key derivation (scrypt) so guessing passphrases is slow. Weak Steghide passphrases, for comparison, can be found quickly with Stegseek.
- "Is it hidden well?" should have an answer you can check, so the detectors ship with the tool.
- JPEG deserves a modern method. At 10% of capacity, stegosaur changes about half as many coefficients as plain matching, and the cost of those changes is about 50 times lower.
- One core, four front ends. A file made by one opens in the others.

| Tool | Covers | Encryption | Hidden second file | Split secrets | Detectability check |
|---|---|---|---|---|---|
| **Stegosaur** | PNG, BMP, TIFF, WebP, PPM, JPEG, WAV, FLAC, text | ChaCha20-Poly1305, scrypt | Yes | Yes | Yes |
| Steghide | JPEG, BMP, WAV, AU | Yes | No | No | No |
| OpenStego | PNG, BMP and others | Optional | No | No | No |
| OutGuess | JPEG, PNM | No | No | No | No |
| F5 | JPEG | Weak | No | No | No |

*From each tool's public documentation; check current versions before relying on it.*

## Benchmarks

![Time to hide, recover and scan images of 1 to 24 megapixels](../../assets/blog/steganography-tutorial/8-speed.png)

Against other Rust libraries on the same machine:

| Operation | Stegosaur | Other library |
|---|---|---|
| Reed-Solomon encode, one block | 1.3 µs | `reed-solomon` 0.2: 7.5 µs |
| Reed-Solomon decode, 8 errors | 8.5 µs | `reed-solomon` 0.2: 53 µs |
| Secret sharing, split 16 KB (3 of 5) | 87 µs | `sharks`: 1.1 ms |
| Secret sharing, combine 16 KB | 20 µs | `sharks`: 654 µs |
| Hide 8 KB in a 512x512 image, fast test key | 1.3 ms | `steganography` 1.0.2: 1.5 ms, no encryption |
| Recover it | 0.71 ms | `steganography` 1.0.2: 0.65 ms, no encryption |

The last two rows are not the same work: stegosaur also encrypts and scatters the data. With normal key settings, key derivation adds about 55 ms.

## Where I ruin the spy fantasy

- Nobody outside the project has audited it. Please don't overthrow anything with it.
- The built-in detectors are classical. A modern machine-learning detector can find more.
- The JPEG detector can't see payloads below about 20% of capacity.
- Resize or recompress the file and your secret is gone, and so is your afternoon.
- If the original cover was ever published, someone can compare the two.

## Links

- Code: https://github.com/tung1883/stegosaur
- Crate: https://crates.io/crates/stegosaur
- API docs: https://docs.rs/stegosaur
- Shorter overview: [Hiding a file is easy](../stegosaur-hiding-files/index.html)

Feedback on the library API is very welcome, and there are [open issues](https://github.com/tung1883/stegosaur/issues) if you're bored: large JPEGs are slower to hide in than I'd like, and I still owe a comparison with Steghide and OutGuess. Roast away.
