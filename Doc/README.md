# Standard Element Catalog

Visual reference of all **247** standard monochrome elements exposed by `schemdraw-mcp-server` in its default **`style="iec"`** mode (rectangular IEC / Russian GOST 2.728-74 passives, circled transistors, op-amp leads, and rectangular `Wheatstone` bridges).

Symbols marked with `*` are provided by [`extra_elements.py`](../extra_elements.py) to cover common GOST/IEC components missing from upstream `schemdraw`.

To regenerate these PNGs:

```bash
python scripts/render_standard_catalog.py --out-dir Doc --dpi 150 --style iec
```

## Category Index

| # | Category | Elements | Preview |
| :-: | :--- | :-: | :--- |
| 1 | [Passives and Magnetics](#1-passives-and-magnetics) | 28 | `01_passives_and_magnetics.png` |
| 2 | [Diodes, LEDs and Thyristors](#2-diodes-leds-and-thyristors) | 14 | `02_diodes_and_thyristors.png` |
| 3 | [Transistors, FETs, Opto, Sensors and Tubes](#3-transistors-fets-opto-sensors-and-tubes) | 42 | `03_transistors_opto_and_tubes.png` |
| 4 | [Op-Amps, Analog, ICs and Two-Ports](#4-op-amps-analog-ics-and-two-ports) | 21 | `04_opamps_analog_and_ics.png` |
| 5 | [Sources, Batteries, Power and Ground](#5-sources-batteries-power-and-ground) | 24 | `05_sources_power_and_ground.png` |
| 6 | [Switches, Buttons and Relays](#6-switches-buttons-and-relays) | 11 | `06_switches_and_relays.png` |
| 7 | [Meters, Transducers and Antennas](#7-meters-transducers-and-antennas) | 16 | `07_meters_transducers_and_antennas.png` |
| 8 | [Connectors, Headers and AC Outlets](#8-connectors-headers-and-ac-outlets) | 25 | `08_connectors_and_outlets.png` |
| 9 | [Logic Gates (IEEE) and GOST 2.743-91 Gates](#9-logic-gates-ieee-and-gost-2743-91-gates) | 23 | `09_logic_and_gost_gates.png` |
| 10 | [DSP and RF Blocks](#10-dsp-and-rf-blocks) | 17 | `10_dsp_and_rf_blocks.png` |
| 11 | [Wires, Buses, Arrows and Annotations](#11-wires-buses-arrows-and-annotations) | 26 | `11_wires_and_annotations.png` |

---

## 1. Passives and Magnetics

28 elements — includes IEC/GOST defaults (`Resistor`, `ResistorVar`, `Potentiometer`, `Photoresistor`, `Fuse`), IEEE zigzag variants, and extra symbols `CapacitorPolar` (aliases: `electrolytic`, `cap_polar`, `elcap`) and `Varistor` (aliases: `mov`, `vdr`).

Useful forwarded parameters: `polar` (`Capacitor`/`Capacitor2`), `core` (`Inductor`/`Inductor2`/`Transformer`), `loops` (`Inductor2`), `t1`/`t2`/`loop` (`Transformer`).

![Passives and Magnetics](01_passives_and_magnetics.png)

## 2. Diodes, LEDs and Thyristors

14 elements — signal, Schottky, Zener, tunnel, TVS, varactor, photodiode, LEDs, SCR, DIAC, TRIAC, and bridge rectifier (`N`, `S`, `E`, `W` anchors).

![Diodes, LEDs and Thyristors](02_diodes_and_thyristors.png)

## 3. Transistors, FETs, Opto, Sensors and Tubes

42 elements — BJTs and JFETs (default `circle=true` in `style="iec"`), MOSFETs, IGBTs, HEMTs, optocoupler, vacuum tubes, plus extra `OptoTriac` (aliases: `opto_triac`, `moc3021`) and `HallSensor` (aliases: `hall`, `hall_sensor`).

Common aliases: `npn`, `pnp`, `nmos`, `pmos`.

![Transistors, FETs, Opto, Sensors and Tubes](03_transistors_opto_and_tubes.png)

## 4. Op-Amps, Analog, ICs and Two-Ports

21 elements — `Opamp` (`leads=true` by default, optional `sign`), `Ic` (custom pin lists), `Ic555`, `IcDIP` (forwarded integer `pins`, `names`, `notch`), `DFlipFlop`, `JKFlipFlop`, `Multiplexer` (forwarded `demux`, `size`), `SevenSegment` (forwarded `digit`, `decimal`, `segcolor`, `anode`, `cathode`), `VoltageRegulator`, two-ports, and IEC rectangular `Wheatstone` bridge (`WheatstoneIEC` in `style="iec"`, forwarded `vout`, `labels`).

![Op-Amps, Analog, ICs and Two-Ports](04_opamps_analog_and_ics.png)

## 5. Sources, Batteries, Power and Ground

24 elements — DC/AC/controlled/waveform sources, batteries, lamps, solar cell, spark gap, and vertical power/ground symbols (`Ground`, `GroundChassis`, `GroundSignal`, `Vdd`, `Vss`).

Common aliases: `gnd`, `vsource`/`voltage_source`, `isource`/`current_source`, `ac_source`.

![Sources, Batteries, Power and Ground](05_sources_power_and_ground.png)

## 6. Switches, Buttons and Relays

11 elements — SPST/SPDT/DPST/DPDT switches, DIP and rotary switches, push button, jumper, reed switch, and relay (`in1`, `in2`, `a`, `b` anchors).

![Switches, Buttons and Relays](06_switches_and_relays.png)

## 7. Meters, Transducers and Antennas

16 elements — analog/digital meters, oscilloscope, microphone, motor, antennas, `elm.Speaker` (`in1`, `in2` anchors), and extra 2-terminal `Buzzer` (aliases: `piezo`, `sounder`).

Note: `speaker` resolves to `elm.Speaker`; use `dsp.speaker` for the DSP block symbol.

![Meters, Transducers and Antennas](07_meters_transducers_and_antennas.png)

## 8. Connectors, Headers and AC Outlets

25 elements — D-sub connectors (`DB9`/`DE9`, `DA15`, `DB25`, `DC37`, `DD50`), pin `Header` (forwarded `rows`, `cols`, `pinsleft`, `pinsright`, `shownumber`, `header_style`), audio/coax/triax jacks and plugs, terminals, and international AC outlets (`OutletA`–`OutletL`).

![Connectors, Headers and AC Outlets](08_connectors_and_outlets.png)

## 9. Logic Gates (IEEE) and GOST 2.743-91 Gates

23 elements — all 16 `schemdraw.logic` gates including restored `functools.partial` gates (`Nand`, `Nor`, `Xor`, `Xnor`, `SchmittNand`) plus all 7 extra GOST 2.743-91 rectangular gates (`GostAnd`, `GostNand`, `GostOr`, `GostNor`, `GostXor`, `GostXnor`, `GostNot`).

Useful forwarded parameters: `inputs`, `inputnots` (IEEE/logic gates), `inputs` (GOST gates). Aliases: `and_gate`, `nand_gate`, `or_gate`, `nor_gate`, `xor_gate`, `xnor_gate`, `not_gate`, `schmitt_nand`, `gost_and`..`gost_not`.

![Logic Gates (IEEE) and GOST 2.743-91 Gates](09_logic_and_gost_gates.png)

## 10. DSP and RF Blocks

17 elements — `dsp.Speaker` plus all 16 unique DSP/RF blocks (`Adc`, `Amp`, `Box`, `Circle`, `Circulator`, `Dac`, `Demod`, `Filter`, `Isolator`, `Mixer`, `Oscillator`, `OscillatorBox`, `Square`, `Sum`, `SumSigma`, `VGA`).

Useful forwarded parameter: `response` for `dsp.filter` (`"lp"`, `"hp"`, `"bp"`, `"notch"`).

![DSP and RF Blocks](10_dsp_and_rf_blocks.png)

## 11. Wires, Buses, Arrows and Annotations

26 elements — wire/arc/bus segments, junction dots, current/voltage labels, tags, rectangles, and callouts.

![Wires, Buses, Arrows and Annotations](11_wires_and_annotations.png)

---

## Custom Module Libraries

Optional block-module definitions live under [`libraries/`](../libraries/). See the preview sheets:

- **Hardware / Arduino Kit (27 modules):** [`libraries/arduino_kit_preview.png`](../libraries/arduino_kit_preview.png) ([SVG](../libraries/arduino_kit_preview.svg))
- **GOST 2.743-91 Digital Logic (38 modules, parametric):** [`libraries/digital_logic_preview.png`](../libraries/digital_logic_preview.png) ([SVG](../libraries/digital_logic_preview.svg), [strict JSON](../libraries/digital_logic_strict_preview.png), [parametric showcase](../libraries/digital_logic_parametric_preview.png), [parametric SVG](../libraries/digital_logic_parametric_preview.svg))

To generate a preview sheet for any custom JSON library:

```bash
python scripts/render_library_catalog.py libraries/digital_logic.json --svg --cols 5 --dpi 150
python scripts/render_library_catalog.py libraries/digital_logic.json --strict --cols 5 --out libraries/digital_logic_strict_preview.png
```

For the full JSON schema, script discovery rules, `SymbolContext` drawing API, and `RESOLVERS` parametric API, see **[Creating Your Own Custom Libraries](../README.md#creating-your-own-custom-libraries)** in the root README.

## Notes on Aliases & Module-Qualified Names

- Secondary aliases sharing the exact same class in `style="iec"` are shown once under their canonical name: `RBox` (`Resistor`), `RBoxVar` (`ResistorVar`), `PotBox` (`Potentiometer`), `PhotoresistorBox` (`Photoresistor`), `*IEC` (`Resistor`, `ResistorVar`, `Potentiometer`, `Photoresistor`, `Fuse`), and `DE9` (`DB9`).
- Re-exports across `logic` and `dsp` that reference the exact same class as `elm` (`Antenna`, `Arrow`, `Arrowhead`, `Dot`, `Ic`, `Line`, `Multiplexer`, `Wire`, `Arc2`, `Arc3`) are shown once.
- Both bare names and module-qualified names (`elm.speaker`, `dsp.speaker`, `logic.nand`, `extra.buzzer`) are accepted by `add_component` and `build_circuit`.
