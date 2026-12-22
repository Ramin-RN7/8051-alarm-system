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

## Authorship

Firmware written by Ramin Nassiri. It was submitted as a two-person course group assignment, so the original source header also lists group partner Nima Baqersaqa.

## License

MIT, see `LICENSE`.
