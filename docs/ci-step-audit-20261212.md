# Every `run:` block, tried on this machine

88 block(s): green 66, not_attempted 15, red_local 4, red_real 1, timeout 2

| job | step | bucket | why | exit | seconds |
|---|---|---|---|---|---|
| chase-nightly | Install what the generators import | `green` | finished, but only with 180s: over the 45s budget | 0 | 12.0 |
| chase-nightly | The whole pipeline again, and name what moved | `red_local` | a module this machine lacks | 2 | 17.58 |
| crosswalk-gate | Install test deps | `green` | - | 0 | 8.69 |
| crosswalk-gate | Install the package | `green` | - | 0 | 7.22 |
| crosswalk-gate | Every crosswalk reproduces its committed result | `green` | - | 0 | 26.41 |
| crosswalk-gate | The evidence index matches its sources | `green` | - | 0 | 2.43 |
| docs-claims | Install | `green` | - | 0 | 12.2 |
| docs-claims | Documentation claims | `green` | finished, but only with 180s: over the 45s budget | 0 | 72.93 |
| docs-claims | Negative control (a wrong version must fail) | `green` | - | 0 | 5.75 |
| docs-claims | Negative control (a wrong published number must fail) | `green` | - | 0 | 19.65 |
| docs-claims | Negative control (a wrong citation year must fail) | `green` | - | 0 | 4.71 |
| docs-claims | Negative control (a control page that lies must fail) | `green` | - | 0 | 5.33 |
| fuzz-smoke | Install the package and the fuzzer | `green` | - | 0 | 9.22 |
| fuzz-smoke | Fuzz the canonicaliser for 30 seconds | `green` | - | 0 | 31.31 |
| generated-in-sync | The reseal loop would commit nothing here | `green` | - | 0 | 0.39 |
| generated-in-sync | And that check can fail | `green` | - | 0 | 0.74 |
| generated-in-sync | Install what the generators import | `green` | - | 0 | 5.89 |
| generated-in-sync | No generated document is stale | `green` | - | 0 | 17.84 |
| generated-in-sync | And that check can fail #2 | `green` | - | 0 | 35.15 |
| generated-in-sync | The receipt is sealed at the commit that carries it | `green` | - | 0 | 0.19 |
| generated-in-sync | And that check can fail #3 | `green` | - | 0 | 0.19 |
| generated-in-sync | Nine writers converge in one pass | `green` | - | 0 | 7.33 |
| generated-in-sync | And that check can fail #4 | `green` | - | 0 | 14.51 |
| lint | Install ruff | `green` | - | 0 | 2.77 |
| lint | Lint | `green` | - | 0 | 0.53 |
| lint | Score gate | `green` | - | 0 | 0.12 |
| lint | Registry coverage | `green` | - | 0 | 0.12 |
| lint | Provenance | `green` | - | 0 | 0.13 |
| lint | Rule freeze | `green` | - | 0 | 0.13 |
| pin-recompute | Does every pin rebuild from the commit that publishes it? | `red_real` | - | 2 | 6.83 |
| register-self-check | The checker's own tests | `green` | - | 0 | 5.79 |
| register-self-check | Every row in the shipped register is well formed | `green` | - | 0 | 0.13 |
| reseal-gate | A tree change must arrive with a re-sealed receipt | `green` | - | 0 | 0.14 |
| sdist-self-check | Build an sdist | `green` | - | 0 | 7.76 |
| sdist-self-check | Run the suite from the unpacked archive | `red_local` | a file only CI lays out | 2 | 0.03 |
| sdist-self-check | Assert the archive carried the whole suite | `red_local` | a file only CI lays out | 1 | 0.01 |
| second-implementation | Install test deps | `green` | - | 0 | 5.89 |
| second-implementation | Node the runner already ships is enough | `green` | - | 0 | 0.05 |
| second-implementation | Read the receipt this pull request ships, instead of writing one | `green` | - | 0 | 1.51 |
| second-implementation | Export the conformance suite | `green` | - | 0 | 1.07 |
| second-implementation | Hostile input is a verdict, not a traceback | `green` | - | 0 | 4.94 |
| second-implementation | Two implementations, one set of failing checks | `green` | - | 0 | 6.4 |
| second-implementation | The tree digest has a second implementation too | `green` | - | 0 | 0.57 |
| second-implementation | A competitor's "reject" must come from the numbers | `green` | - | 0 | 7.28 |
| second-implementation | Every check has an artefact that makes it fail | `green` | - | 0 | 0.49 |
| second-implementation | Two defects at once must not explain each other away | `green` | - | 0 | 1.02 |
| second-implementation | A forgery that agrees with itself | `green` | - | 0 | 0.21 |
| second-implementation | An anchor must arrive from outside the bundle | `green` | - | 0 | 0.31 |
| second-implementation | One file, no install | `green` | - | 0 | 0.44 |
| second-implementation | The anchor in the tree still verifies | `green` | - | 0 | 3.73 |
| second-implementation | The dashboard and the runner agree on seven checks | `green` | - | 0 | 2.29 |
| second-implementation | The 0.4.0 pin is still plain sha256sum | `green` | - | 0 | 2.37 |
| second-implementation | The anchor channel is named in exactly one place | `green` | - | 0 | 2.34 |
| second-implementation | The witness constants still match what we cite | `green` | - | 0 | 2.36 |
| second-implementation | The line of anchors, judged by both implementations | `green` | - | 0 | 7.11 |
| second-implementation | A stale anchor has to be distinguishable from a current one | `green` | - | 0 | 6.71 |
| second-implementation | The publisher check, done twice | `green` | - | 0 | 4.84 |
| second-implementation | An anchor can carry a moment, and must not lie about it | `green` | - | 0 | 2.81 |
| second-implementation | The second implementation must not drift | `green` | - | 0 | 6.21 |
| test | Install test deps | `green` | - | 0 | 5.74 |
| test | Install the package (exercises the build backend + console entry point) | `green` | - | 0 | 5.06 |
| test | Read the receipt this pull request ships, instead of writing one | `green` | - | 0 | 1.46 |
| test | The CI test leg, as the Makefile defines it | `timeout` | did not finish in 180s (attempt 2) |  | 180.01 |
| test-macos | Install test deps | `not_attempted` | this machine is linux; the job is pinned to macos-latest |  |  |
| test-macos | Install Go, because one test really runs it | `not_attempted` | this machine is linux; the job is pinned to macos-latest |  |  |
| test-macos | The platform-dependent branches, named | `not_attempted` | this machine is linux; the job is pinned to macos-latest |  |  |
| test-macos | Read the receipt this pull request ships, instead of writing one | `not_attempted` | this machine is linux; the job is pinned to macos-latest |  |  |
| test-macos | Run the suite | `not_attempted` | this machine is linux; the job is pinned to macos-latest |  |  |
| test-macos | The lock, on this platform | `not_attempted` | this machine is linux; the job is pinned to macos-latest |  |  |
| test-with-extras | Install the suite with every optional dependency present | `green` | finished, but only with 180s: over the 45s budget | 0 | 68.84 |
| test-with-extras | Read the receipt this pull request ships, instead of writing one | `green` | - | 0 | 1.6 |
| test-with-extras | Run the whole suite and refuse a dependency-shaped skip | `timeout` | did not finish in 180s (attempt 2) |  | 180.01 |
| trust-chain | Install test deps | `green` | - | 0 | 6.31 |
| trust-chain | Install the package | `green` | - | 0 | 5.53 |
| trust-chain | The whole chain, in order | `green` | - | 0 | 24.87 |
| verdict | Record this run's needs | `green` | - | 0 | 0.01 |
| verdict | Sort this run's jobs | `green` | - | 0 | 0.16 |
| verdict | Say what the verdict means | `red_local` | a file only CI lays out | 1 | 0.02 |
| verdict | Ask whether this machine could push | `green` | - | 0 | 0.58 |
| windows-clone-bytes | Install test deps | `not_attempted` | this machine is linux; the job is pinned to windows-latest |  |  |
| windows-clone-bytes | Re-checkout the tree the way Git-for-Windows does by default | `not_attempted` | this machine is linux; the job is pinned to windows-latest |  |  |
| windows-clone-bytes | Measure where this checkout differs from the stored blobs | `not_attempted` | this machine is linux; the job is pinned to windows-latest |  |  |
| windows-clone-bytes | No file may disagree with the blob its hash was recorded over | `not_attempted` | this machine is linux; the job is pinned to windows-latest |  |  |
| windows-probes | Install test deps | `not_attempted` | this machine is linux; the job is pinned to windows-latest |  |  |
| windows-probes | Install the package | `not_attempted` | this machine is linux; the job is pinned to windows-latest |  |  |
| windows-probes | Every crosswalk reproduces its committed result under cmd.exe | `not_attempted` | this machine is linux; the job is pinned to windows-latest |  |  |
| windows-probes | The probe command is wired to more than one family | `not_attempted` | this machine is linux; the job is pinned to windows-latest |  |  |
| windows-probes | Why the probes failed (diagnosis only) | `not_attempted` | this machine is linux; the job is pinned to windows-latest |  |  |

`red_local` is not a failure of the block: it is this machine missing something the runner has. `red_real` is the one worth reading - it is the CI failure that would otherwise arrive after a push.

Slowest block seen: `test` / `The CI test leg, as the Makefile defines it` at 180.0s against a 180s budget. A `timeout` row records the budget it was given, not a verdict about the block: with `--retry-timeouts` a block that overran is retried once at 4x, and a row that then finishes keeps its own colour with `over_budget` set.
