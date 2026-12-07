"""One ink drawing per post, shown under the summary. Each draws itself when it scrolls into view."""
import math, random

def p(d, i=0, c=""):
    return f'<path d="{d}" class="ink draw {c}" pathLength="1" style="--i:{i}"/>'

def t(x, y, s, a="middle"):
    return f'<text x="{x}" y="{y}" text-anchor="{a}">{s}</text>'

def dot(x, y, d, r=3.5, c=""):
    return f'<circle cx="{x:.1f}" cy="{y:.1f}" r="{r}" class="dot {c}" style="--d:{d}ms"/>'

def rect(x, y, w, h, i, c=""):
    return p(f"M{x} {y}h{w}v{h}h{-w}Z", i, c)

def cat():
    b = p("M20 110H215C235 110 238 100 240 90C232 70 236 52 248 44L244 14L272 32Q295 24 318 32L346 14L342 44C354 52 358 70 350 90C352 100 356 110 376 110H620")
    b += p("M272 62v6M318 62v6M289 80l6 5l6-5M265 82l-40-6M265 90l-38 6M325 82l40-6M325 90l38 6", 3)
    for k, ch in enumerate("01101000"):
        b += f'<text x="{420+k*24}" y="80" class="dot bit" style="--d:{1500+k*140}ms" text-anchor="middle">{ch}</text>'
    return b + t(504, 132, "a secret in the lowest bits"), "A cat drawn in one line, with hidden bits beside it"

def stego():
    b = p("M30 112C90 112 130 104 170 90C190 60 240 45 300 45C370 45 420 62 450 84C465 70 480 62 500 62C525 62 540 76 525 86C505 94 480 88 462 100C455 108 440 112 430 112L425 128H405L400 112H255L250 128H230L225 108C190 108 150 118 30 112")
    for k, (x, y, h) in enumerate([(185, 72, 22), (222, 55, 30), (268, 46, 38), (322, 46, 38), (372, 54, 30), (415, 70, 22)]):
        b += p(f"M{x-18} {y+6}L{x} {y-h}L{x+18} {y}", 2 + k)
    r = random.Random(5)
    b += "".join(dot(r.uniform(200, 410), r.uniform(62, 100), 2000 + k * 70, 2.5) for k in range(22))
    return b + p("M502 74h1", 2), "A stegosaurus in ink with scattered hidden dots inside"

def testing():
    b = p("M180 135L320 12L460 135Z") + p("M227 94H413", 2) + p("M273 53H367", 3)
    b += t(320, 120, "unit and property") + t(320, 79, "integration") + t(320, 44, "e2e")
    for k, (x, y) in enumerate([(70, 40), (120, 100), (540, 50), (580, 108), (505, 20)]):
        b += p(f"M{x-9} {y-9}l18 18M{x+9} {y-9}l-18 18", 4 + k)
    return b + t(558, 142, "bugs not imagined"), "A test pyramid, with uncaught bugs around it"

def formal():
    pos = [(60, 75), (170, 35), (170, 115), (300, 75), (420, 35), (420, 115)]
    b = ""
    for i, (a, z) in enumerate([(0, 1), (0, 2), (1, 3), (2, 3), (3, 4), (3, 5), (4, 5)]):
        (x1, y1), (x2, y2) = pos[a], pos[z]
        l = math.hypot(x2 - x1, y2 - y1); ux, uy = (x2 - x1) / l, (y2 - y1) / l
        ex, ey = x2 - ux * 17, y2 - uy * 17
        b += p(f"M{x1+ux*17:.0f} {y1+uy*17:.0f}L{ex:.0f} {ey:.0f}m{-ux*8-uy*5:.0f} {-uy*8+ux*5:.0f}L{ex:.0f} {ey:.0f}l{-ux*8+uy*5:.0f} {-uy*8-ux*5:.0f}", i)
    for k, (x, y) in enumerate(pos):
        b += p(f"M{x-15} {y}a15 15 0 1 0 30 0a15 15 0 1 0-30 0", k) + dot(x, y, 1200 + k * 260, 6)
    b += p("M510 20V130", 7) + p("M550 75a24 24 0 1 0 48 0a24 24 0 1 0-48 0M561 64l26 22M587 64l-26 22", 8)
    return b + t(574, 128, "unreachable"), "A state graph whose every state is checked, with the bad state walled off"

def philosophy():
    return (p("M20 75C90 75 150 10 190 45S120 140 100 90S230 5 255 80S150 130 160 60S290 20 270 105S190 90 235 45S330 70 340 75H620")
            + t(180, 145, "complexity") + t(500, 100, "a deep, simple interface")), "A tangled line that unravels into a straight one"

def devops():
    b = rect(400, 15, 130, 120, 0) + "".join(rect(412, y, 106, 24, 1 + k) + dot(500, y + 12, 1600 + k * 250) for k, y in enumerate([28, 62, 96]))
    b += "".join(p(f"M270 {y}h40", 3) for y in range(15, 140, 24)) + p("M270 15V135M310 15V135", 2)
    b += "".join(p(f"M290 {y}v24", 4) for y in (15, 63, 111)) + p("M40 75H262", 5) + p("M252 68l12 7l-12 7", 6) + p("M310 75H400", 7)
    b += p("M105 42a13 13 0 1 0 .1 0M118 55h40m-12 0v10m12-10v14", 8)
    return b + t(130, 105, "ssh key") + t(290, 148, "firewall") + t(465, 148, "server"), "A key passing through a firewall to a server"

def design():
    b = rect(40, 55, 90, 40, 0) + t(85, 80, "clients") + rect(250, 55, 100, 40, 2) + t(300, 80, "balancer") + p("M130 75H250", 1)
    for k, y in enumerate([12, 60, 108]):
        b += p(f"M350 75C400 75 400 {y+17} 450 {y+17}", 3 + k) + rect(450, y, 80, 34, 4 + k) + t(490, y + 22, "replica")
        b += p(f"M530 {y+17}C560 {y+17} 560 75 580 75", 6 + k)
    return b + p("M580 55a20 8 0 1 0 40 0a20 8 0 1 0-40 0v40a20 8 0 0 0 40 0v-40", 9), "Requests fanning out from a load balancer to replicas and a database"

def dsa():
    b = p("M60 10V125H580")
    fns = [("1", lambda x: 8), ("log n", lambda x: 10 * math.log2(1 + x * 15)), ("n", lambda x: x * 72), ("n log n", lambda x: x * 20 * math.log2(1 + x * 63)), ("n²", lambda x: 330 * x * x)]
    for k, (n, f) in enumerate(fns):
        pts = [(60 + i * 5, 125 - f(i / 96)) for i in range(97) if f(i / 96) <= 112]
        b += p("M" + " L".join(f"{x:.0f} {y:.1f}" for x, y in pts), 1 + k * 2) + t(pts[-1][0] + 8, pts[-1][1] + 4, f"O({n})", "start")
    return b + t(320, 146, "input size"), "Growth curves from constant to quadratic"

def inference():
    b = ""
    for k, w in enumerate(["The", "cat", "sat", "on", "the", "mat"]):
        x = 40 + k * 94
        b += rect(x, 12, 70, 30, k * 2) + t(x + 35, 32, w) + p(f"M{x+35} 42V70", k * 2 + 1)
        b += "".join(rect(x + 10, 118 - j * 16, 50, 11, k * 2 + 1) for j in range(3)) + dot(x + 35, 57, 700 + k * 400, 4)
    return b + t(320, 148, "each token leaves its keys and values in the cache"), "Tokens decoded one by one, each adding to the KV cache"

def left_to_solve():
    """Anybody sends a proof; one checker decides."""
    b = ""
    for k, y in enumerate((12, 54, 96)):                      # three people
        b += p(f"M48 {y}a7 7 0 1 0 .1 0M48 {y+14}v12m-10-8h20m-10 8l-8 10m8-10l8 10", k)
        b += p(f"M68 {y+16}C150 {y+16} 180 75 262 75", 3 + k)  # their proofs converge
        b += dot(110 + k * 14, y + 16 + (75 - y - 16) * (0.12 + k * 0.05), 1500 + k * 320, 4)
    b += rect(262, 38, 86, 74, 6) + p("M262 55h86", 7) + t(305, 51, "Lean") + t(305, 90, "checks")
    b += p("M348 62C400 62 420 40 468 40", 8) + p("M458 33l11 7l-11 7", 9) + p("M492 38l10 12l20-26", 10)
    b += p("M348 92C400 92 420 116 468 116", 8) + p("M458 109l11 7l-11 7", 9) + p("M496 105l20 20M516 105l-20 20", 11)
    b += t(48, 152, "anyone") + t(570, 42, "proved") + t(570, 120, "rejected")
    return b, "Three people sending proofs into a Lean checker, which accepts or rejects each"

def bounded():
    """All memory up front, every loop with an end."""
    b = "".join(rect(110 + k * 48, 66, 42, 42, k) for k in range(8))
    b += "".join(dot(131 + k * 48, 87, 1400 + k * 180, 8) for k in range(5))
    b += p("M110 52V42H488V52", 8) + t(299, 32, "reserved up front")
    b += p("M506 56V118M514 56V118", 9) + t(510, 140, "the limit")
    b += p("M40 87H100", 10) + p("M90 80l11 7l-11 7", 11) + t(52, 112, "work")
    b += p("M560 76l10 12l22-28", 12) + t(576, 112, "assert")
    return b, "A fixed row of memory slots with a hard stop at the end and a check mark beside it"

ART = {"left-to-solve": left_to_solve, "tigerstyle-and-power-of-10": bounded,
       "steganography-tutorial": cat, "stegosaur-hiding-files": stego, "testing-code": testing, "formal-verification": formal,
       "software-engineering-philosophy": philosophy, "devops-01-linux-server-foundations": devops,
       "system-design-01-foundations": design, "dsa-01-cost-models": dsa, "ai-infra-01-how-inference-works": inference}

def art(slug):
    if slug not in ART:
        return None
    body, label = ART[slug]()
    return f'<svg class="river" viewBox="0 0 640 155" role="img" aria-label="{label}">{body}</svg>'
