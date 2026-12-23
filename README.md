# 8051 Alarm System (Keil C51)

Embedded C firmware for a multi-zone alarm panel on an 8051-family microcontroller.
Written for the OTH Regensburg course *Multicore & Multiprocessor Design for Reliable Embedded Systems*.

Only change to the original source: the two student ID numbers were removed from the header comment (lines 5 and 6). Everything else is byte-identical.

## Intended alarm behavior

Six alarm inputs (zones) drive six LEDs, with an acknowledge button and a reset button:

| Zone input | Operator action | LED |
|---|---|---|
| Normal | none | off |
| Abnormal | none | flashing |
| Abnormal | acknowledge | steady on |
| Normal (fault cleared) | none | steady on |
| Normal (fault cleared) | reset | off |

(The state table comes from the assignment brief; the archived firmware implements most of the intended behavior, but the latch edge cases below are not fully compliant.)

Pin use, as read from `src/alarm_system.c`:

| Port | Pins | Function |
|---|---|---|
| P1 | P1.0 to P1.5 | alarm inputs, one per zone (active high) |
| P1 | P1.6 | acknowledge button |
| P1 | P1.7 | reset button |
| P2 | P2.0 to P2.5 | zone LEDs |

Flashing is done with a software busy-wait delay (`Delay()`), not a timer.

## Verified toolchain and hardware

- Source includes `<reg52.h>` (Keil C51 register definitions for 8052-class parts).
- Built and debugged in Keil µVision (C51) in **simulation mode**, with the Parallel Port 1 and 2 windows. The project's build output in the recorded demo shows `0 Error(s), 0 Warning(s)`.
- Exact microcontroller part: not specified. It was only run in the simulator, so this repo says "8051-family" and nothing narrower.
- No physical hardware, wiring or board is documented. **No hardware test is claimed.**

## Build

Keil µVision (C51): create a project for your 8051/8052 part, add `src/alarm_system.c`, build.
No flashing instructions are documented, so none are given.

Optional compile check without Keil (SDCC 4.2.0):

```
sh build-check/sdcc-compile-check.sh
```

Result when run for this repo: compiles and links with no errors (291 bytes of code in SDCC). That is a compile check with a different compiler. It is not a Keil build, a simulation, or a hardware test.

## Known limitations (from reading the code)

- An acknowledged LED may stay lit when its fault clears, but a new alarm in another zone can overwrite the held output before reset. For example, after zone 1 is acknowledged and clears, a zone 2 fault can replace the zone 1 display.
- A fault that clears before acknowledgement may leave its LED off; the latched event is not reliably retained until reset. The original source is preserved, rather than silently changing the assignment implementation.

- Acknowledge and reset share bits 6 and 7 of P1 and are compared for exact values, so pressing both together is ignored.
- `P1` is initialised to `0x00`. On a real 8051 the port pins must be written high before they can be read as inputs; this was only exercised in the simulator.
- The assignment title mentions remote monitoring; the code contains no communication or remote feature.

## V2: AI-assisted follow-up (2026)

[`v2/alarm_system_v2.c`](v2/alarm_system_v2.c) is a separate follow-up written with AI assistance in December 2026. The original coursework firmware in `src/` was written independently, is unchanged, and remains the main project.

**Fix 1: the input port.** The original writes `P1 = 0x00`. On a standard 8051 this switches on each pin's pull-down transistor, so the pins cannot work as inputs. V2 writes `P1 = 0xFF`: each pin is then held high only by a weak internal pull-up, and the outside circuit can set its level.

**Fixes 2 and 3: two latch bugs.** The original forgets its alarms whenever all inputs return to normal:

- After an acknowledged fault has cleared, a new alarm in another zone switches off the first zone's LED.
- A fault that clears before it is acknowledged is lost (once no other zone is still active).

V2 clears alarm memory only through reset, keeps flashing while any alarm is unacknowledged, and also reads the zones during the blink delay. A zone that turns abnormal again flashes again until acknowledged; in the original this happened only if the blink loop had ended in between.

**Change 4: the reset rule.** In the original, reset also forgets an alarm that has gone but was never acknowledged, and marks a still active one as acknowledged. In V2, reset clears only acknowledged alarms whose input is back to normal. It never acknowledges an alarm, and unacknowledged zones keep flashing while the button is held.

| Zone state | Event | Next state |
|---|---|---|
| off | input abnormal | flashing |
| flashing | input returns to normal | flashing |
| flashing | acknowledge | steady |
| flashing, input abnormal or normal | reset | flashing |
| steady | input returns to normal | steady |
| steady | input turns abnormal again | flashing |
| steady, input abnormal | reset | steady |
| steady, input normal | reset | off |

**Test evidence.** `v2/run_tests.py` compiles with SDCC 4.2.0 and runs the 8051 binaries in the uCsim simulator, applying inputs as outside pin levels ([full output](v2/test-results.txt)).

| Build | 64 earlier checkpoints | 21 reset-rule checkpoints |
|---|---|---|
| V2 | 64 | 21 |
| Original, as built | 10 (it cannot see its inputs) | 4 |
| Original, `P1` register overwritten by the simulator (logic only) | 42 | 8 |

The third row skips the port set-up to compare alarm logic. Its differences come from the two latch bugs, the re-activation rule and the reset rule. Writing the register like this hides the port bug, so it is not used to test V2.

Three of the 64 earlier checkpoints have new expected results because of the reset rule: reset now leaves a never acknowledged alarm flashing, whether its input is still abnormal or has returned to normal (two single-zone checkpoints and one after the open-line test).

These are simulator results from the AI-assisted follow-up; the author has not repeated them. V2 has **not** been built or simulated in Keil µVision and has **not** been tested on hardware.

```
python3 v2/run_tests.py    # needs sdcc and sdcc-ucsim, takes several minutes
```

**Before using real hardware** (none of this is tested)

- Inputs are active high. All eight `P1` lines must be held low by the outside circuit when idle; a line left open reads high (alarm, or both buttons pressed).
- A passive pull-down must beat the internal pull-up. By calculation from Atmel AT89-series limits, about 1 kΩ works; 10 kΩ is not guaranteed to.
- LED outputs are active high. A standard 8051 pin cannot supply LED current this way, so a driver is needed.
- The exact microcontroller was never specified. Parts with port mode registers need those set as well.

**Remaining limits**

- Inputs are polled, with no interrupts or debouncing. While flashing, a pulse shorter than the sampling step (roughly 12 ms in the SDCC build) can be missed.
- Acknowledge and reset are read once per blink cycle (about 4.9 s in the SDCC build at 11.0592 MHz), so a button may need to be held that long. Keil timing will differ.
- Acknowledge covers every remembered alarm, including one that arrived moments earlier. While the button is held, new alarms are acknowledged at once.

## Authorship

Firmware written by Ramin Nassiri. It was submitted as a two-person course group assignment, so the original source header also lists group partner Nima Baqersaqa.

## License

MIT, see `LICENSE`.
