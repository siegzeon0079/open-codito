# Layer 3 - CODESYS ST and IL agent guide

Practical reference for agents inspecting or drafting Structured Text (ST)
and Instruction List (IL) in CODESYS V2.3 and V3 projects. For container
formats, see [`codesys_format.md`](codesys_format.md). For graphical
authoring and rendering, see
[`CODESYS_GRAPHICAL_SPEC.md`](CODESYS_GRAPHICAL_SPEC.md).

## Scope and safety boundary

`open-co3` is a read-only offline inspector. It can classify and display
source, declarations, references, and graph data; it does not compile,
execute, validate against a target runtime, or prove machine safety.
Never execute project code as part of analysis. Treat generated code,
renderings, and lowered ST as drafts. Before commissioning, verify all
changes in the CODESYS IDE with the exact target, library versions, and
configuration, then complete the site's approved hardware-in-the-loop
and safety validation. A successful parse is not a successful build or
safety review.

Use English ASCII for synthetic identifiers, tag names, comments, string
literals, and fixture file names. Preserve source text when reporting on
real projects; do not silently normalize or invent project content.

## Verified Standard.library function block pins

The tables below describe the CODESYS `Standard.library` interfaces
documented in the current CODESYS online help. Pins shown are declared
FB inputs and outputs, not optional graphical `EN` / `ENO` pins. In
particular, CODESYS `CTU`, `CTD`, and `CTUD` use `WORD` count values and
the pin names `RESET` / `LOAD`; these differ from the generic IEC
counter declaration often shown with `INT`, `R`, and `LD`.

| FB | Input pins | Output pins | Data types | Scan behavior |
| --- | --- | --- | --- | --- |
| `TON` | `IN`, `PT` | `Q`, `ET` | `IN: BOOL`, `PT: TIME`; `Q: BOOL`, `ET: TIME` | A rising `IN` starts the on-delay. `Q` becomes true when `PT` has elapsed while `IN` remains true. A falling `IN` resets the delay and `Q`. |
| `TOF` | `IN`, `PT` | `Q`, `ET` | `IN: BOOL`, `PT: TIME`; `Q: BOOL`, `ET: TIME` | `Q` is true while `IN` is true. A falling `IN` starts the off-delay; `Q` becomes false after `PT`. A rising `IN` resets the delay. |
| `TP` | `IN`, `PT` | `Q`, `ET` | `IN: BOOL`, `PT: TIME`; `Q: BOOL`, `ET: TIME` | A rising `IN` starts a pulse and sets `Q` true for `PT`. `ET` reports elapsed pulse time and remains at its terminal value after the pulse. |
| `CTU` | `CU`, `RESET`, `PV` | `Q`, `CV` | `CU: BOOL`, `RESET: BOOL`, `PV: WORD`; `Q: BOOL`, `CV: WORD` | A rising `CU` increments `CV`. `RESET` true resets `CV` to zero. `Q` is true when `CV >= PV`. |
| `CTD` | `CD`, `LOAD`, `PV` | `Q`, `CV` | `CD: BOOL`, `LOAD: BOOL`, `PV: WORD`; `Q: BOOL`, `CV: WORD` | A rising `CD` decrements `CV`. `LOAD` true loads `PV` into `CV`. `Q` is true when `CV = 0`. |
| `CTUD` | `CU`, `CD`, `RESET`, `LOAD`, `PV` | `QU`, `QD`, `CV` | `CU: BOOL`, `CD: BOOL`, `RESET: BOOL`, `LOAD: BOOL`, `PV: WORD`; `QU: BOOL`, `QD: BOOL`, `CV: WORD` | Rising `CU` increments and rising `CD` decrements `CV`. `RESET` true clears it; `LOAD` true loads `PV`. `QU` is true when `CV >= PV`; `QD` is true when `CV = 0`. |
| `R_TRIG` | `CLK` | `Q` | `CLK: BOOL`; `Q: BOOL` | `Q` is true for the invocation that detects a false-to-true `CLK` transition. |
| `F_TRIG` | `CLK` | `Q` | `CLK: BOOL`; `Q: BOOL` | `Q` is true for the invocation that detects a true-to-false `CLK` transition. |
| `SR` | `SET1`, `RESET` | `Q1` | `SET1: BOOL`, `RESET: BOOL`; `Q1: BOOL` | Set-dominant latch: `SET1` true sets `Q1`; `RESET` true clears it unless `SET1` is also true. |
| `RS` | `SET`, `RESET1` | `Q1` | `SET: BOOL`, `RESET1: BOOL`; `Q1: BOOL` | Reset-dominant latch: `RESET1` true clears `Q1`; `SET` true sets it only when reset is not active. |

Official CODESYS references: [`TON`](https://content.helpme-codesys.com/en/libs/Standard/Current/Timer/TON.html),
[`TOF`](https://content.helpme-codesys.com/en/libs/Standard/Current/Timer/TOF.html),
[`TP`](https://content.helpme-codesys.com/en/libs/Standard/Current/Timer/TP.html),
[`CTU`](https://content.helpme-codesys.com/en/libs/Standard/Current/Counter/CTU.html),
[`CTD`](https://content.helpme-codesys.com/en/libs/Standard/Current/Counter/CTD.html),
[`CTUD`](https://content.helpme-codesys.com/en/libs/Standard/Current/Counter/CTUD.html),
[`R_TRIG`](https://content.helpme-codesys.com/en/libs/Standard/Current/Trigger/R_TRIG.html),
[`F_TRIG`](https://content.helpme-codesys.com/en/libs/Standard/Current/Trigger/F_TRIG.html),
[`SR`](https://content.helpme-codesys.com/en/libs/Standard/Current/Bistable/SR.html),
and [`RS`](https://content.helpme-codesys.com/en/libs/Standard/Current/Bistable/RS.html).
Confirm interfaces in the exact installed library version before using
them; target-specific library versions can differ.

## Variable scopes, pragmas, and V2.3/V3 differences

| Declaration | Agent interpretation |
| --- | --- |
| `VAR` | POU-local declarations. Variables belong to a POU instance; do not confuse a POU's persistent instance data with a function's call-local result. |
| `VAR_INPUT` | Values supplied by the caller and read by the POU. |
| `VAR_OUTPUT` | Values written by the POU and observed by the caller. |
| `VAR_IN_OUT` | Caller-owned storage passed by reference; the POU can read and write it. |
| `VAR_TEMP` | Temporary call storage; it is not persistent scan-to-scan state. Do not declare timer, trigger, counter, or other stateful FB instances here. |
| `VAR_GLOBAL` | Global variables, commonly declared in a Global Variable List (GVL). |
| `VAR_EXTERNAL` | A declaration that references a global variable declared elsewhere; resolve it against the matching GVL/configuration. |
| `VAR_CONFIG` | Configuration-specific bindings for external variables. Treat it as a target/configuration binding, not as a substitute for an ordinary GVL. |
| `RETAIN` | Requests retention across the runtime's applicable restart classes. Exact behavior depends on runtime, target, and memory mapping. |
| `PERSISTENT` | Requests persistent storage across applicable application/restart operations. Verify download and reset behavior for the target; do not infer it from the declaration alone. |

SP22 GVL objects include `PersistentVars` (`VAR_GLOBAL PERSISTENT RETAIN`,
`TypeGuid = 261bd6e6-249c-4232-bb6f-84c2fbeef430`) and `TaskLocalGVL`
(`TypeGuid = c2cda7a9-0ba4-4146-b563-22a42fa0eb72`). Declarations can
group names (`a, b : BOOL;`), and `VAR_INPUT xEnable : BOOL; END_VAR`
can appear on one line.

A V3 GVL can use the `qualified_only` attribute:

```iecst
{attribute 'qualified_only'}
VAR_GLOBAL
    xStart : BOOL;
END_VAR
```

Reference the symbol as `GVL_IO.xStart`. Qualification prevents ambiguous
unqualified global names and makes ownership explicit. Do not remove the
qualifier or shorten the reference when documenting such a project.

CODESYS V3 supports object-oriented surfaces such as `METHOD`,
`PROPERTY`, `EXTENDS`, and `IMPLEMENTS`, subject to the selected compiler
profile. V2.3 projects are primarily flat POUs, GVLs, and DUTs; do not
project V3 namespace or OOP structure onto a V2.3 file.

A V2.3 `.EXP` can contain multiple objects. The parser splits top-level
`VAR_GLOBAL`, `TYPE`, `PROGRAM`, `FUNCTION_BLOCK`, and `FUNCTION`
sections. A preceding object pragma can name an embedded object:

```iecst
(* @OBJECT := 'GVL_Pumps' *)
VAR_GLOBAL
    xPump1 : BOOL;
END_VAR

PROGRAM PUMP_MAIN
VAR
    xReady : BOOL;
END_VAR
(* @END_DECLARATION := '0' *)
xReady := xPump1;
END_PROGRAM
```

The `@OBJECT` pragma is useful for naming a GVL that otherwise has no
explicit declaration name. Preserve the `@END_DECLARATION` marker and
section order when editing an `.EXP` fixture.

## What open-co3 preserves

Each decoded POU exposes `raw_decl` and parsed `variables`, plus
`st_code` for ST and IL text bodies. Sources include PLCopen `<ST>` /
`<IL>`, V3 ZIP `TextLines` or `TextBlobForSerialisation`, V2.3 `.EXP`
body text, and FBS `.st` objects. Project summaries also expose GVLs,
DUTs, tasks, and libraries. Inspect the raw declaration and body when a
normalized field is incomplete; never infer code that was not decoded.

SP22 native `.export` bodies also extract `TextBlobForSerialisation`
(alongside legacy `TextLines`). Native `.export` XML is capped at 96 MiB;
PLCopen and symbol-configuration XML use a 32 MiB cap. `.project`
preserves permission-locked FBs even when CODESYS XML or native export
skips them.

The V3 SP13 downgrade case can leave a POU's `TextLines` blank even when
fragments remain in a string table. `--recover-strings` reports advisory
fragments only. Treat them as evidence of text that may have existed,
not as recovered or executable source.

## Data types and literals

| Type | Practical notes |
| --- | --- |
| `BOOL` | Boolean state or condition. |
| `BYTE`, `WORD`, `DWORD` | 8-, 16-, and 32-bit bit strings; do not treat them as signed integers without an explicit conversion. |
| `INT`, `DINT` | Commonly 16-bit and 32-bit signed integer types. |
| `UINT`, `UDINT` | Commonly 16-bit and 32-bit unsigned integer types. |
| `REAL`, `LREAL` | Commonly 32-bit and 64-bit floating-point types. Confirm target support and precision. |
| `TIME` | Duration, not a wall-clock timestamp. Examples: `T#500ms`, `T#2s`. |
| `STRING` | Text value; define an explicit capacity when the project requires one, for example `STRING(80)`. |
| `STRUCT` | Record-like DUT with named fields. |
| `ENUM` | Named finite state values; use stable English ASCII member names. |
| `ARRAY[0..N] OF T` | Bounds are inclusive; verify the declared range and element type. |

Example DUTs:

```iecst
TYPE ST_MotorStatus :
STRUCT
    xRunning : BOOL;
    nFaultCode : UINT;
END_STRUCT
END_TYPE

TYPE E_MotorState :
(
    Idle,
    Starting,
    Running,
    Fault
);
END_TYPE

TYPE A_SampleBuffer : ARRAY[0..15] OF REAL;
END_TYPE
```

## Common ST pitfalls and idioms

### Keep stateful instances persistent

Declare stateful FB instances in a persistent POU scope:

```iecst
VAR
    fbStartDelay : TON;
    fbStartEdge : R_TRIG;
END_VAR
```

Do not place these instances in `VAR_TEMP`; their edge history and timer
state must survive between task scans.

### Call timers every scan

Call the timer unconditionally and drive `IN` low when the condition is
false, so the timer can observe the reset condition:

```iecst
fbStartDelay(IN := xStartRequest, PT := T#500ms);
xStartReady := fbStartDelay.Q;
```

Do not gate the FB call inside an `IF` that skips the call on the reset
scan. If a call is intentionally gated, document the hold/reset behavior
and verify it on the target.

### Use non-blocking state machines

Advance state from scan-visible conditions. Avoid waiting loops or
delays that prevent the task from returning to the runtime. Include an
explicit `ELSE` path so an invalid state has a defined response:

```iecst
CASE eState OF
    Idle:
        IF xStart THEN
            eState := Starting;
        END_IF;
    Starting:
        IF fbStartDelay.Q THEN
            eState := Running;
        END_IF;
    Running:
        IF xStop THEN
            eState := Idle;
        END_IF;
ELSE
    eState := Fault;
END_CASE;
```

### Numeric and IL details

- Avoid exact `REAL` equality for measured values. Compare with a
  documented tolerance or range, and handle invalid sensor values.
- Integer division truncates according to the integer result type.
  Convert an operand to `REAL`/`LREAL` before division when a fractional
  result is required.
- Check denominators before `DIV`; never assume a parseable expression
  is safe for a running controller.
- IL accumulator operations lower to ordinary ST expressions. For
  example: `LD a` initializes the accumulator (`acc := a`); `AND b` and
  `OR b` combine Boolean values; `MUL b` and `DIV b` apply arithmetic;
  `ST result` stores the accumulator (`result := acc`). Preserve
  evaluation order and operand types when explaining a conversion.

## Cross-reference and OOP notes

`open-co3 --xref` classifies symbols as `read`, `write`, or `call`.
Assignment scanning treats a simple left-hand side as a write and scans
the right-hand side for reads; string literals and comments are removed
before tokenization. An identifier followed by `(` is treated as a call.
Declared-but-unreferenced symbols are reported with `unused: true`.
The current keyword/type skip sets are uppercase; use conventional
uppercase ST keywords in synthetic fixtures so they are not counted as
identifier reads.

FBS projects can expose methods, actions, properties, interfaces, and
transitions as separate views. V3 POU Actions use type GUID
`8ac092e5-3128-4e26-9e7e-11016c6684f2` and are classified as
`kind="action"`, alongside interfaces, methods, and properties. V3 OOP
terms include `EXTENDS` and `IMPLEMENTS`; use them only when the
project/compiler profile supports the relevant feature. SoftMotion and
device channel names are reportable only where they are present in the
decoded IR. Do not invent address mappings that the inspector did not
extract.

## Agent verification checklist

1. Inspect the intended project with
   `open-co3 --json --xref path/to/project` and check the process exit
   status. Treat nonzero status as an error. For synthetic/demo
   verification, require zero project warnings; for real projects, triage
   each `projects[].warnings` item rather than hiding or dismissing it.
2. Review `xref.symbols` for unexpected `unused: true` declarations.
   Explain intentional unused declarations; do not delete symbols merely
   to silence the report.
3. Keep synthetic identifiers, tags, comments, and demo strings English
   ASCII. Preserve real project names when reporting actual inputs.
4. Open generated or inspected ST in the open-codito viewer. Confirm the
   ST card highlights and displays the expected body, then compare
   `Download .st` output with the inspected source. For a synthetic
   fixture, reload and re-inspect it and compare the parsed `st_code`;
   this is a text round-trip check, not a compiler or semantic validator.
5. Before commissioning, compile and review the code in the matching
   CODESYS IDE and complete the approved target/hardware-in-the-loop and
   safety checks.
