#!/usr/bin/env python3
"""Behaviour tests for the original and V2 alarm firmware.

Both sources are compiled with SDCC and the resulting 8051 binaries are executed
in uCsim (s51). This is a simulation on a PC: it is NOT Keil uVision and NOT hardware.

Needs: python3, sdcc, sdcc-ucsim.   Run:  python3 v2/run_tests.py

Inputs are applied as EXTERNAL PIN LEVELS (set hardware port[1]). The simulator reads
a pin as (P1 register AND outside level), so firmware that leaves the register at 0
sees nothing. Writing the P1 register directly would hide that bug; it is kept only
as one clearly labelled comparison column, to show the original's alarm logic.
"""
import concurrent.futures, os, pathlib, re, subprocess, sys, tempfile

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parent
SOURCES = {"original": ROOT / "src" / "alarm_system.c", "V2": HERE / "alarm_system_v2.c"}
CLOCK = "11.0592M"
ACK, RESET = 0x40, 0x80
SETTLE, WINDOW, PRESS = 6.0, 10.5, 6.0      # seconds of simulated time


def build(name, source, out):
    d = out / name
    d.mkdir()
    r = subprocess.run(["sdcc", "-mmcs51", f"-I{ROOT / 'build-check'}", str(source),
                        "-o", str(d / "a.ihx")], capture_output=True, text=True)
    if r.returncode:
        sys.exit(r.stderr)
    size = re.search(r"ROM/EPROM/FLASH\s+\S+\s+\S+\s+(\d+)", (d / "a.mem").read_text()).group(1)
    warnings = (r.stdout + r.stderr).strip()
    print(f"compile {name:8s}: OK, {size} bytes of code, warnings: {warnings or 'none'}")
    return d / "a.ihx"


class Board:
    """One power-up of the firmware inside uCsim."""

    def __init__(self, ihx, force_register=False):
        self.force_register = force_register
        self.p = subprocess.Popen(["stdbuf", "-oL", "s51", "-t", "8052", "-X", CLOCK, str(ihx)],
                                  stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                  stderr=subprocess.STDOUT, text=True)
        self.tag, self.t, self.zones, self.buttons = 700000000, 0.0, 0, 0
        self.bad_bits = False
        if not force_register:
            self._apply()                   # outside circuit holds all inputs low from power-up
        self.advance(0.02)                  # let start-up code initialise the ports

    def cmd(self, *cmds):
        self.tag += 1
        self.p.stdin.write("".join(c + "\n" for c in cmds) + f"expression {self.tag}\n")
        self.p.stdin.flush()
        lines = []
        for line in self.p.stdout:
            if line.strip() == str(self.tag):
                return "".join(lines)
            lines.append(line)
        raise RuntimeError("simulator stopped unexpectedly")

    def advance(self, seconds):
        """Run for some simulated time and return the sampled LED port values."""
        # commands are sent in batches: the simulator is slow to answer single ones
        end, trace = self.t + seconds, []
        while end - self.t > 0.005:
            left, batch = int((end - self.t) / 1.55e-6), []
            while left > 0 and len(batch) < 600:
                n = max(20, min(16000, left))
                batch += [f"step {n}", "dump sfr 0xa0 0xa0"]     # about 25 ms per sample
                left -= n
            out = self.cmd(*batch, "state")
            self.t = float(re.findall(r"since last reset=\s*([\d.e+-]+) sec", out)[-1])
            trace += [int(v, 16) for v in re.findall(r"P2:\s+0b[01]+ 0x([0-9a-f]{2})", out)]
        return trace

    def _apply(self):
        level = self.zones | self.buttons
        if self.force_register:
            # overwrites the P1 register, bypassing the firmware's port set-up
            self.cmd(f"set memory sfr 0x90 0x{level:02x}")
        else:
            self.cmd(f"set hardware port[1] 0x{level:02x}")

    def latch(self):
        """The P1 output register itself ('dump sfr' would give the pin levels instead)."""
        out = self.cmd("info hardware port[1]")
        return int(re.findall(r"^P1\s+[01]{8} 0x([0-9a-f]{2})", out, re.M)[-1], 16)

    def open_inputs(self):
        """Nothing outside pulls the lines low: all eight read high."""
        self.zones, self.buttons = 0x3F, ACK | RESET
        self._apply()

    def on(self, *zones):
        for z in zones:
            self.zones |= 1 << (z - 1)
        self._apply()

    def off(self, *zones):
        for z in zones:
            self.zones &= ~(1 << (z - 1))
        self._apply()

    def press(self, button):
        self.buttons = button
        self._apply()
        self.advance(PRESS)
        self.buttons = 0
        self._apply()

    def leds(self):
        """Zones 1..6 from left to right: '.' off, 'S' steady on, 'F' flashing."""
        self.advance(SETTLE)
        trace = self.advance(WINDOW)
        self.bad_bits |= any(v & 0xC0 for v in trace)
        out = ""
        for bit in range(6):
            seen = {(v >> bit) & 1 for v in trace}
            out += "F" if seen == {0, 1} else ("S" if seen == {1} else ".")
        return out

    def close(self):
        self.p.kill()
        self.p.wait()


# ---------------- scenarios: each yields (checkpoint, expected, observed) ----------------

def power_up(b):
    yield "no input", "......", b.leds()

def one_zone_cycle(zone):
    def run(b):
        mark = lambda c: "".join(c if i == zone - 1 else "." for i in range(6))
        b.on(zone);          yield f"zone {zone} abnormal", mark("F"), b.leds()
        b.press(ACK);        yield "acknowledged", mark("S"), b.leds()
        b.off(zone);         yield "fault cleared", mark("S"), b.leds()
        b.press(RESET);      yield "reset", "......", b.leds()
    return run

def all_six(b):
    b.on(1, 2, 3, 4, 5, 6);  yield "all six abnormal", "FFFFFF", b.leds()
    b.press(ACK);            yield "acknowledged", "SSSSSS", b.leds()
    b.off(1, 2, 3, 4, 5, 6); yield "all cleared", "SSSSSS", b.leds()
    b.press(RESET);          yield "reset", "......", b.leds()

def simultaneous_partial_clear(b):
    b.on(1, 3, 6);           yield "zones 1,3,6 together", "F.F..F", b.leds()
    b.press(ACK);            yield "acknowledged", "S.S..S", b.leds()
    b.off(3);                yield "zone 3 cleared", "S.S..S", b.leds()
    b.press(RESET);          yield "reset", "S....S", b.leds()

def second_alarm_while_first_active(b):
    b.on(1); b.advance(SETTLE); b.press(ACK)
    b.on(2);                 yield "zone 1 acked and active, zone 2 new", "SF....", b.leds()

def reset_after_ack_still_abnormal(b):
    b.on(2); b.advance(SETTLE); b.press(ACK)
    b.press(RESET);          yield "reset while zone 2 still abnormal", ".S....", b.leds()

def reset_without_ack_still_abnormal(b):
    b.on(2); b.advance(SETTLE)
    b.press(RESET);          yield "reset, never acked, still abnormal", ".F....", b.leds()  # CHANGED

def both_buttons(b):
    b.on(5); b.advance(SETTLE)
    b.press(ACK | RESET);    yield "ack and reset pressed together", "....F.", b.leds()

def edge1_overwrite(b):
    b.on(1); b.advance(SETTLE); b.press(ACK); b.off(1)
    yield "zone 1 acked, then cleared", "S.....", b.leds()
    b.on(2);                 yield "EDGE 1: zone 2 activates", "SF....", b.leds()
    b.press(ACK);            yield "acknowledged", "SS....", b.leds()
    b.off(2);                yield "zone 2 cleared", "SS....", b.leds()
    b.press(RESET);          yield "reset", "......", b.leds()

def edge2_clears_before_ack(b):
    b.on(4); b.advance(2.0); b.off(4)
    yield "EDGE 2: zone 4 clears before ack", "...F..", b.leds()
    b.press(ACK);            yield "acknowledged afterwards", "...S..", b.leds()
    b.press(RESET);          yield "reset", "......", b.leds()

def edge2_two_faults(b):
    b.on(2, 5); b.advance(SETTLE); b.off(2)
    yield "zone 2 cleared, zone 5 active, no ack", ".F..F.", b.leds()
    b.off(5);                yield "zone 5 cleared too, no ack", ".F..F.", b.leds()

def edge2_short_pulse(offset):
    def run(b):
        b.on(1); b.advance(SETTLE + offset)
        b.on(3); b.advance(0.05); b.off(3)
        yield f"50 ms pulse on zone 3 during blinking (+{offset}s)", "F.F...", b.leds()
    return run

def same_zone_again(b):
    b.on(1); b.advance(SETTLE); b.press(ACK); b.off(1); b.advance(SETTLE)
    b.on(1);                 yield "zone 1 faults again after ack and clear", "F.....", b.leds()

def refault_while_other_active(b):
    b.on(1, 2); b.advance(SETTLE); b.press(ACK); b.off(1); b.advance(SETTLE)
    b.on(1);                 yield "zone 1 faults again, zone 2 still active", "FS....", b.leds()

def reset_cleared_unacked(b):
    b.on(6); b.advance(2.0); b.off(6); b.advance(SETTLE)
    b.press(RESET);          yield "reset keeps a cleared, unacknowledged alarm", ".....F", b.leds()  # CHANGED


# ---------------- input initialisation and detection ----------------

def port_released(b):
    yield "P1 register after start-up (FF = pins released)", "0xFF", f"0x{b.latch():02X}"

def detect_zone(zone):
    def run(b):
        mark = "".join("F" if i == zone - 1 else "." for i in range(6))
        b.advance(1.0); b.on(zone); b.advance(0.05); b.off(zone)
        yield f"50 ms input on P1.{zone - 1} only, board idle", mark, b.leds()
    return run

def open_lines(b):
    b.open_inputs()
    yield "all 8 lines left open (read high)", "FFFFFF", b.leds()
    b.buttons = 0; b.off(1, 2, 3, 4, 5, 6)
    yield "lines then held low (alarms remembered)", "FFFFFF", b.leds()
    b.press(RESET)
    yield "reset (nothing acknowledged yet)", "FFFFFF", b.leds()  # CHANGED


# ---------------- reset rule: clears only acknowledged alarms whose input is normal ----------------

def reset_case_cleared_unacked(b):
    b.on(4); b.advance(2.0); b.off(4); b.advance(SETTLE)
    b.press(RESET);          yield "A cleared, unacked: reset", "...F..", b.leds()
    b.press(RESET);          yield "A second reset", "...F..", b.leds()
    b.press(ACK);            yield "A then acknowledge", "...S..", b.leds()
    b.press(RESET);          yield "A then reset", "......", b.leds()

def reset_case_active_unacked(b):
    b.on(2); b.advance(SETTLE)
    b.press(RESET);          yield "B active, unacked: reset", ".F....", b.leds()
    b.off(2);                yield "B then input returns to normal", ".F....", b.leds()
    b.press(RESET);          yield "B reset again", ".F....", b.leds()

def reset_case_cleared_acked(b):
    b.on(3); b.advance(SETTLE); b.press(ACK); b.off(3)
    yield "C cleared, acked: before reset", "..S...", b.leds()
    b.press(RESET);          yield "C reset", "......", b.leds()

def reset_case_active_acked(b):
    b.on(5); b.advance(SETTLE); b.press(ACK)
    b.press(RESET);          yield "D active, acked: reset", "....S.", b.leds()
    b.off(5);                yield "D then input returns to normal", "....S.", b.leds()
    b.press(RESET);          yield "D reset again", "......", b.leds()

def mixed_setup(b):
    """zone 1 cleared unacked, 2 active unacked, 3 cleared acked, 4 active acked"""
    b.on(3, 4); b.advance(SETTLE); b.press(ACK); b.off(3); b.advance(SETTLE)
    b.on(1, 2); b.advance(2.0); b.off(1)

def reset_mixed(b):
    mixed_setup(b);          yield "mixed zones 1-4: before reset", "FFSS..", b.leds()
    b.press(RESET);          yield "mixed: reset (only zone 3 goes off)", "FF.S..", b.leds()
    b.press(ACK);            yield "mixed: then acknowledge", "SS.S..", b.leds()
    b.press(RESET);          yield "mixed: then reset (only zone 1 goes off)", ".S.S..", b.leds()

def reset_held(b):
    mixed_setup(b); b.advance(SETTLE)
    b.buttons = RESET; b._apply()
    yield "reset HELD: unacked zones keep flashing", "FF.S..", b.leds()
    b.on(6);                 yield "reset held: new alarm on zone 6", "FF.S.F", b.leds()
    b.off(4);                yield "reset held: acked zone 4 returns to normal", "FF...F", b.leds()

def reset_held_from_quiet(b):
    b.on(3); b.advance(SETTLE); b.press(ACK); b.off(3); b.advance(SETTLE)
    b.buttons = RESET; b._apply()
    yield "reset held, only a cleared acked alarm", "......", b.leds()
    b.on(6);                 yield "reset still held, new alarm on zone 6", ".....F", b.leds()


GROUPS = [
    ("ORDINARY OPERATION", [power_up] + [one_zone_cycle(z) for z in range(1, 7)]),
    ("SIMULTANEOUS, ACKNOWLEDGE, RESET", [all_six, simultaneous_partial_clear,
        second_alarm_while_first_active, reset_after_ack_still_abnormal,
        reset_without_ack_still_abnormal, both_buttons, reset_cleared_unacked, same_zone_again]),
    ("EDGE CASE 1: acknowledged LED overwritten", [edge1_overwrite]),
    ("EDGE CASE 2: fault lost before acknowledgement", [edge2_clears_before_ack, edge2_two_faults]
        + [edge2_short_pulse(o) for o in (0.3, 1.5, 3.0, 4.2)]),
    ("INTENDED DIFFERENCE FROM THE ORIGINAL", [refault_while_other_active]),
]
GROUPS.append(("INPUT INITIALISATION AND DETECTION",
               [port_released] + [detect_zone(z) for z in range(1, 7)] + [open_lines]))
NEW_GROUP = ("NEW: RESET RULE (clears only acknowledged alarms with a normal input)",
             [reset_case_cleared_unacked, reset_case_active_unacked, reset_case_cleared_acked,
              reset_case_active_acked, reset_mixed, reset_held, reset_held_from_quiet])
COLUMNS = [("original pins", "original", False),      # label, build, force the register?
           ("original forced", "original", True),
           ("V2 pins", "V2", False)]


def run_one(ihx, scenario, force_register=False):
    board = Board(ihx, force_register)
    try:
        rows = list(scenario(board))
        return rows, board.latch(), board.bad_bits
    finally:
        board.close()


def main():
    with tempfile.TemporaryDirectory() as tmp:
        tmp = pathlib.Path(tmp)
        bins = {n: build(n, src, tmp) for n, src in SOURCES.items()}
        # V2 with only the port line put back, to prove the tests can catch that bug
        fixed = SOURCES["V2"].read_bytes()
        assert fixed.count(b"P1 = 0xFF;") == 1
        (tmp / "masked.c").write_bytes(fixed.replace(b"P1 = 0xFF;", b"P1 = 0x00;"))
        bins["V2+0x00"] = build("V2+0x00", tmp / "masked.c", tmp)

        pool = concurrent.futures.ThreadPoolExecutor(os.cpu_count() or 2)
        groups = GROUPS + [NEW_GROUP]
        jobs = [[[pool.submit(run_one, bins[build_name], sc, forced) for _, build_name, forced in COLUMNS]
                 for sc in scenarios] for _, scenarios in groups]

        print(f"\nsimulator: uCsim s51, 8052 core, {CLOCK}Hz   LEDs shown as zones 1..6"
              "   . off   S steady   F flashing")
        print("'pins' = inputs driven as outside pin levels (the real input path)")
        print("'forced' = P1 register overwritten by the simulator: bypasses the port set-up, logic only")
        totals = {label: {"earlier": [0, 0], "reset": [0, 0]} for label, _, _ in COLUMNS}
        bad_bits, latches = False, {label: set() for label, _, _ in COLUMNS}
        for (title, scenarios), group_jobs in zip(groups, jobs):
            kind = "reset" if title == NEW_GROUP[0] else "earlier"
            print(f"\n== {title}\n{'checkpoint':50s} expected  " + "".join(f"{l:17s}" for l, _, _ in COLUMNS))
            for scenario_jobs in group_jobs:
                results = []
                for (label, _, _), job in zip(COLUMNS, scenario_jobs):
                    rows, latch, bad = job.result()
                    results.append(rows)
                    latches[label].add(latch)
                    bad_bits |= bad
                for row in zip(*results):
                    name, want = row[0][0], row[0][1]
                    cells = ""
                    for (label, _, _), (_, _, got) in zip(COLUMNS, row):
                        totals[label][kind][0] += got == want
                        totals[label][kind][1] += 1
                        cells += f"{got:6s} {'ok' if got == want else 'DIFF':10s}"
                    print(f"{name:50s} {want:9s} {cells.rstrip()}", flush=True)

        print("\n== CHECKPOINTS MATCHING THE V2 SPECIFICATION")
        for label, t in totals.items():
            seen = ", ".join(f"0x{v:02X}" for v in sorted(latches[label]))
            print(f"{label:16s}: earlier {t['earlier'][0]}/{t['earlier'][1]}   "
                  f"new reset {t['reset'][0]}/{t['reset'][1]}   P1 register at end of runs: {seen}")

        print("\n== CAN EACH INPUT METHOD SEE THE PORT BUG?  (V2 with P1 = 0x00 put back, all six zones active)")
        seen = {}
        for forced, how in ((False, "pins  "), (True, "forced")):
            seen[forced] = run_one(bins["V2+0x00"], all_six, forced)[0][0][2]
            verdict = "bug HIDDEN" if seen[forced] == "FFFFFF" else "bug DETECTED"
            print(f"inputs as {how}: LEDs {seen[forced]}  -> {verdict}")
        print(f"P2.6/P2.7 ever driven high during observations: {'YES' if bad_bits else 'no'}")

        v2 = totals["V2 pins"]
        passed = (all(ok == n for ok, n in v2.values()) and latches["V2 pins"] == {0xFF}
                  and seen[False] == "......" and seen[True] == "FFFFFF" and not bad_bits)
        print(f"RESULT: {'PASS' if passed else 'FAIL'}")
        sys.exit(0 if passed else 1)


if __name__ == "__main__":
    main()
