# Selected OpenCode v2 Qualification (U7 and U30)

## Supported delegation

U7 exercises explicit managed v2 launch inside the established persistent MkChad
profile. The public wrapper delegates lifecycle to the installed MkChad command;
container-tools owns profile identity and native instance execution. Neither
helper takes ownership of OpenCode's native registry. The selected backend is
foreground `opencode serve`, reached through the architecture/Node-major writable
npm prefix and existing bootstrap, not native OpenCode start/restart commands.

The reviewed base SIF plus the U3 installed candidate package is a qualification
fixture. Production Dockerfile/package selections remain the published v1;
U30's local candidate-image path below selects real local U29 packages separately.
Production launchers retain their existing CPU/NVIDIA identity semantics. All
four launchers share a profile for the same GPU mode, while CPU and NVIDIA
profiles have different identities. The native proof below covers CPU only.

There are three cwd contracts: the bootstrap restores the **caller payload cwd**,
the detached backend actually runs in the **managed state-file parent**, and
lifecycle state publishes **HOME as launch context** for this fresh managed
launch. These values must not be substituted for each other. XDG, DB and writable
npm locations in the qualification fixture are private.

## Passed native host evidence

The operator ran, and the coordinator reviewed:

`/data1/matthew/mkchad-v1-v2/u7/host-results/35beee/result.json`

with its adjacent `RESULTS.md`. It is `mkchad.u7-host-evidence/v1`, status
`passed-scoped-host-checks`: **15/15 checks passed, 26 phases exited 0, no
timeouts, 43.258 seconds, exact cleanup complete**. This is historical proof of
the recorded runner and unchanged production wrappers, not a run performed by
the session that promoted the maintained harness. Its reports, fixture and
`host-results/latest-result.json` are retained externally and read-only here.

| Identity | Recorded value |
| --- | --- |
| msk_containers source | `6fcffc71925143efc3875fea446b325d67c1426e` |
| MkChad lifecycle source | `9be13824bbfb39f6e417ed58ffbd8c99b3b81d18` |
| container-tools source | `54599d8852362ce83e061b56beaeb5dc78fe83f3` |
| Tool identity | `1.0.0-dev`, `x86_64`, `ct-mount-plan-v1` |
| Host runtime | `/usr/bin/singularity`, SingularityCE `v3.10.0.r115.ge4932a5d3` |
| Runtime SHA256 | `305d5001d6cb71a73b06e3f035a6a8e667ca43fd44677fd68786bbf29160c389` |
| Base SIF SHA256 | `0443a4be2062ffaf281930edbc6c767a5d01c94094052ee4f3ea56a93407e4a3` |
| Candidate | `2.0.26-mkchad.0`, native Linux x64, Node24 prefix |
| Installed binary SHA256 | `8e47527a93f7240ce81b83b3a6731f4dc27826292a4f42675534c1734ba4409d` |
| Tarball SHA256 | `c67884d31e6b39de062d59a5a5849bb9e14b882863ed1cc95af72e601ae08494` |
| Candidate build baseline | `1103212a3a48ad777404fed747c43614fe667b01` |
| Candidate source snapshot | `c6865faede9c6b55b8184267f2cb8baa71f9e774` |
| Full CPU profile digest | `c10af2f7e1d4ed308d33bb41c4c7577d3fdd0111e917bbf90278a94398ea7a8f` |
| Validated profile record digest | `9b2d378897042a964ada187d215ff0e4e857134fd6aa31a5248e68d890c9fe7f` |

CA-authenticated TLS `/api/info` returned 200 with the pinned backend PID,
version and `persistentPty: true`. Wrong/missing authentication returned 401 both
before and after broker replacement. Separate installed-wrapper status/start
calls reused the same generation, backend/broker identities and control socket.
Broker replacement changed generation/broker while preserving the backend.
Managed stop reported inactive and removed state/control authority; the shared
instance's profile remained readable until verified exact native cleanup, whose
exact-name native report returned `{"instances": []}`. No production-wrapper
defect was demonstrated.

Package metadata remains **source-only** (source-provenance/compatibility-check
capabilities). The observed `/api/info` capability is real runtime evidence for
this exact host/image/package/profile; it does not upgrade package metadata or
qualify GPU, ARM64, U30, the final image, live adoption, or the separate P2
readiness issue. Coordinator integration/authoritative U7 acceptance and the U8
dependency gate remain coordinator-owned.

## Maintained harness

`tests/opencode_server_runtime_test.sh` is now a thin entrypoint to
`tests/opencode_runtime/run.py`. `stage.py` creates a private standalone snapshot
using explicit local source commits, package, complete tools package and image
inputs. It executes no SIF/candidate and downloads nothing; only the selected
container-tools compile-time JSON version is invoked. Selected source paths
must be clean at the requested full commits. Test/documentation edits elsewhere
do not invalidate unchanged production inputs.

The lifecycle sequence, profile validation, cleanup ordering and bounded proc
probe are retained from the passed task bundle, rather than implementing another
lifecycle manager. `probe.py` and `profile-runtime.py` retain the proven code
byte-for-byte. Mechanical generalization separates source code, input bundle and
output roots; adds explicit native opt-in, input inventory/hash admission and
test-fixture refusal; removes an unused cleanup keyword while retaining the
single shared cleanup deadline; and versions new reports as
`mkchad.u7-host-evidence/v2`.
This generalized entrypoint has local verification, **not a new native host run**.
Its future runs have their own recorded runner/input/runtime identities; they
must not be presented as the exact runner that produced `35beee`.

### Stage once, outside the checkout

Run from the owning `msk_containers` checkout. Set `data_root` to an existing
authorized disposable root (`/tmp/mkchad-v1` by workspace default; the authorized
U7 data-volume exception is `/data1/matthew/mkchad-v1-v2/u7`). Set `image`,
`mkchad_source`, `tools_bin`, `package` and `tarball` to explicit absolute reviewed
local inputs. `package` is the already-installed `opencode-ai` directory with
`package.json` and `bin/opencode`; `tools_bin` is a complete six-file package,
not a raw checkout. No npm installation is performed.

```bash
bundle="$data_root/u7-snapshot-new"
PYTHONDONTWRITEBYTECODE=1 python3 tests/opencode_runtime/stage.py \
  --data-root "$data_root" --output "$bundle" \
  --wrapper-source "$PWD" \
  --wrapper-commit 6fcffc71925143efc3875fea446b325d67c1426e \
  --mkchad-source "$mkchad_source" \
  --mkchad-commit 9be13824bbfb39f6e417ed58ffbd8c99b3b81d18 \
  --tools-bin "$tools_bin" \
  --tools-commit 54599d8852362ce83e061b56beaeb5dc78fe83f3 \
  --package "$package" --tarball "$tarball" --image "$image" \
  --image-sha256 0443a4be2062ffaf281930edbc6c767a5d01c94094052ee4f3ea56a93407e4a3 \
  --binary-sha256 8e47527a93f7240ce81b83b3a6731f4dc27826292a4f42675534c1734ba4409d \
  --tarball-sha256 c67884d31e6b39de062d59a5a5849bb9e14b882863ed1cc95af72e601ae08494
```

Staging refuses existing/symbolic output, unsupported paths, wrong commits,
dirty selected files, nonregular inputs or mismatched hashes/metadata/tool
identity. Failure preserves partial output; choose a fresh output for retry.
The bundle contains Git snapshots, exact tools/package/tarball copies, a hash
manifest and three standalone runtime scripts. It does not contain the SIF,
private runtime fixtures, local fake runtime, full historical records or secrets.
The SIF is referenced read-only and rehashed. Staged inputs are approximately
296 MiB, with about 202 MiB copied per native fixture, plus DB/logs/TLS; extracted
SIF scratch may require several additional GiB.

### Native opt-in (real host terminal only)

```bash
PYTHONDONTWRITEBYTECODE=1 bash tests/opencode_server_runtime_test.sh \
  --run-native --bundle "$bundle" --data-root "$data_root" \
  --results-root "$data_root/u7-native-new" --runtime /usr/bin/singularity

# Equivalent standalone snapshot command:
PYTHONDONTWRITEBYTECODE=1 python3 "$bundle/run.py" \
  --run-native --bundle "$bundle" --data-root "$data_root" \
  --results-root "$data_root/u7-native-new" --runtime /usr/bin/singularity
```

Never direct this command at the historical `host-results` parent. Each run
allocates a fresh six-hex private child under the selected results parent;
`latest-result.json` changes only in that selected parent. Existing children are
never overwritten. Omitted results parent defaults to `DATA/runtime-results`,
never checkout output. Bundle/results must be separate descendants of data root.
Roots are canonical absolute paths limited to letters, digits, `_`, `.`, `/`, `-`
because mount configuration and shell payloads embed them. Keep result paths
short enough for the Unix control socket; too-long paths are unavailable.

Requires Linux x86_64, Python 3.9+, Bash/coreutils, a provisioned real runtime and
the pinned SIF/package/tools. Container markers are refused before any runtime or
candidate call. Runtime override must be absolute and named `singularity` or
`apptainer`; Singularity retains production selection priority. Omitted runtime
searches fixed system/`/opt` paths. There is no runtime-mode retry or fake success.

Exit codes: **0** scoped checks passed; **1** failure/incomplete cleanup; **2**
invalid roots/CLI; **77** unavailable/refused, including absent native opt-in or
missing runtime; **130** interrupted. Unreached checks are explicitly unavailable,
never passed. Reports preserve `behavior_changed: false`, `u7_acceptance: false`.
Budget is 15 minutes plus one 3-minute cleanup allowance, with shorter per-phase
deadlines. A stalled filesystem syscall remains subject to kernel completion.

### Isolation and exact cleanup

The disclosed private CPU runtime front end execs the real hash-recorded runtime
and propagates failures. It restores clean storage/payload environment through
status's `env -i` boundary. It applies explicit private HOME, `/tmp`, `/var/tmp`,
fixture and read-only bundle mounts only on SIF exec/instance start; existing
instance exec inherits those mounts. It refuses unscoped instance operations,
GPU and optional host projections outside the authorized data root. Task mount
and runtime configs replace live user configs. All XDG/npm/DB/temp roots are
private, project discovery/model fetch/update/file watching are disabled, and
credentials are synthetic private config/stdin inputs, never argv/log secrets.

Before start, closed `instance identity --json` freezes full digest/name and
expected fields, requires the instance root to remain absent and verifies
exact-name native absence. Identity-only does **not** publish root/profile/index.
After launch, supported full-digest root profile inspection and exact native
profile capture/inspection must agree in full. This avoids pinned tool
`instance inspect`'s internal `/tmp` report (which hit EDQUOT in earlier probes)
without modifying the tool binary or child source. Existing pending/index
journals are bounded and must match; publication before index is supported.

Failure/interruption cleanup validates both profiles before managed wrapper
stop, requires stop to succeed/remove state and control, then revalidates both
profiles before exact native instance stop and exact-name absence. Missing,
malformed or mismatched authority leaves cleanup incomplete and the fixture
preserved. There is no broad list, `--all`, guessed cleanup or state-PID signal.
SIGKILL/power loss cannot run cleanup; retained reports identify the last phase.

The proc probe reads only the fixture's recorded backend. Boot/birth/exact argv
and runtime/launch executable identities bracket directory-relative bounded cwd
and environment reads; mismatch emits no JSON. Only allowlisted nonsecret
environment keys are output. It provides no signaling authority.

### Deterministic owning-child checks

Wrapper tests install only launchers, then create a disclosed co-located fake
tools package; the server suite builds the real pinned child locally to compare
profile identities. No host-package archive environment variables or download
are required. The optional third argument selects an existing absolute build
root; default is `/tmp/mkchad-v1`. Work must be a fresh canonical absolute
descendant, outside the checkout. Unsupported/unrooted/reused paths exit 2.
All CMake and temporary outputs are beneath the work directory.

```bash
bash tests/opencode_server_wrapper_test.sh "$data_root/wrapper-new" \
  nvim/bin/mkchad-opencode-server "$data_root"
bash tests/nvim_shell_wrapper_test.sh "$data_root/shell-new" \
  nvim/bin/nvim_shell "$data_root"
PYTHONDONTWRITEBYTECODE=1 python3 tests/opencode_runtime/selftest.py \
  --bundle "$bundle" --data-root "$data_root" --output "$data_root/local-new"
```

Local selftests may read the original `host-tests` input bundle without altering
it, avoiding repeated large input staging. They cover real installation, exact
pinned-tool publication/pending recovery/cleanup ordering (six fake-native
contracts), identity/procfs denial/mismatch, auth redaction, timeout/interruption,
root admission and staging failures. Local reports use distinct
`mkchad.u7-local-boundary-fixture/v2` or
`mkchad.u7-local-control-flow-fixture/v2` schemas. `fixture-native.py` is test-only,
not staged into standalone native bundles and refused by native dispatch. Tests
inject it only at a mocked boundary; no SIF, candidate or service is launched.
Fixture evidence cannot qualify native support.

## U30 exact local candidate images

### Candidate context and build boundary

`nvim/stage_opencode_candidate.py` accepts `--arch x64|arm64`, an absolute
`--package` tarball and fresh absolute `--output` outside the checkout whose
parent already exists. `--check-package` validates the archive/metadata without
writing output or requiring a builder. Exit 0 means validation/staging only;
exit 1 diagnoses mismatch/I/O and retains partial output; argument errors exit 2.
It invokes no binary, builder or network client. It checks the exact U29 package
hash, version, platform, libc, family, binary/web/helper metadata and Bun selection
from `nvim/opencode-candidates.json`. It never extracts an untrusted archive.

The staged context contains the exact tarball, generated `Dockerfile`, generated
`component-manifest.json`, and `candidate-selection.json`. The recipe reuses the
maintained architecture Dockerfile up to the published OpenCode install, retaining
its actual Fedora digest and all existing package/library/helper prerequisites.
It replaces the release download with offline installation of the local package.
There are no hypothetical v2 release URLs or changes to production release pins.
Build output still depends on the maintained recipe's floating dependencies and
native builder caches; capture actual image bytes/digests, not just source pins.

For the accepted U29 inputs, the canonical local package paths are:

```bash
task=/tmp/mkchad-v1/opencode-v2-port/u30
x64_package=/tmp/mkchad-v1/opencode-v2-port/u29/candidate-native-build-01/packages/opencode-ai-2.0.26-mkchad.1-linux-x64.tgz
arm64_package=/tmp/mkchad-v1/opencode-v2-port/arm64-docker-0b7169a1663a48b2ac118a4bc270228e/artifacts/opencode-ai-2.0.26-mkchad.1-linux-arm64.tgz
# From msk_containers; select fresh outputs if these contexts already exist.
python3 -B nvim/stage_opencode_candidate.py --arch x64 \
  --package "$x64_package" --output "$task/candidate-x64"
python3 -B nvim/stage_opencode_candidate.py --arch arm64 \
  --package "$arm64_package" --output "$task/candidate-arm64"
```

The build-time checks require the matching Linux Node24 key and embedded npm
prefix, offline install without scripts, exact installed binary SHA-256, selected
`opencode` path and full `.1` version. All build-time HOME/XDG/cache/tmp/service/DB
paths are disposable. This checks the compiled CLI's basic library loading only
when the build runs; it is not actual PTY-helper execution. U29's helper proof is
inherited package evidence, not candidate-image proof. The generator does not
recompile OpenCode or repeat the completed ARM64 package build.

On an operator host with provisioned Docker Buildx and SingularityCE/Apptainer,
build **serially**. For example, x64 from the staged context:

```bash
timeout --foreground --kill-after=10s 30m docker buildx build --platform linux/amd64 \
  --output "type=docker,dest=$task/x64-image.tar" \
  --metadata-file "$task/x64-build.json" -t mkchad-u30-x64:local "$task/candidate-x64"
timeout --foreground --kill-after=10s 30m singularity build --fakeroot \
  "$task/x64-candidate.sif" "docker-archive://$task/x64-image.tar"
sha256sum "$task/x64-image.tar" "$task/x64-candidate.sif"
```

Use a fresh output for retries. ARM64 uses `linux/arm64`, `candidate-arm64` and
architecture-specific output names. An emulated image build/runtime must remain
labelled Docker-emulated ARM64; it does not establish native ARM64 hardware or
Singularity support. Native ARM qualification requires provisioned ARM64 hardware,
runtime and matching tools. Neither architecture has observed U30 image/SIF hashes
or native library/helper/TLS runtime proof from this container harness. Docker,
Singularity and Apptainer are unavailable here; no real builder/runtime was run.
NVIDIA behavior is preserved by deterministic wrapper tests but U30 GPU runtime
qualification remains unavailable independently of CPU results.

### Exact `.1` x64 runtime selection

The maintained staging CLI adds `--candidate-version 2.0.26-mkchad.1`; omitted
selection retains the historical `.0` default. The package must match the selected
version. The runner derives exact tarball, backend and TLS-info version checks
from that selection. For `.1`, a new isolated `image-candidate` phase independently
checks the SIF's embedded binary digest, version, manifest and Node key so a correct
writable package cannot mask an old image. Incompatible image/architecture/Node
keys or an old selected backend explicitly fail. Historical `.0` results remain
historical; they do not qualify U30. The runner's existing Linux x64/Node24/CPU
admission and cleanup/TLS disposition are unchanged. It is **not an ARM64 runner**.

After the host integrates the child, stage a fresh bundle with the existing
staging command above, supplying the host-reviewed clean wrapper/lifecycle commits,
complete x64 tools package and **actual newly built SIF**. Use `.1` tarball/binary
hashes from `nvim/opencode-candidates.json` and add:

```bash
--candidate-version 2.0.26-mkchad.1
```

Then run `tests/opencode_server_runtime_test.sh --run-native` with that new bundle,
explicit task data/results roots and the provisioned absolute native runtime as
shown above. Host integration, native image/helper proof and final U30 acceptance
remain prerequisites. The existing TLS probe observes `persistentPty` capability;
it does not itself create a PTY. Actual helper execution in each candidate image
and an ARM64 persistent/TLS run remain unobserved, not implicit passes.

### Focused deterministic checks

`python3 -B tests/opencode_candidate_test.py` covers candidate recipes for both
architectures, exact hash/architecture/refusal, generated manifest separation and
`.1` runtime staging with old-package refusal. The tooling suite includes it.
`nvim_shell_wrapper_test.sh` additionally checks incompatible inherited
`MSK_NPM_GLOBAL_ROOT`/`NPM_CONFIG_PREFIX` (architecture and Node major); matching
or unset selections retain existing selection/caller-cwd behavior. The server
wrapper suite characterizes all four shared profiles, XDG/npm binds and distinct
CPU/NVIDIA identities without a native runtime. These are integration regression
checks, not additional OpenCode-native conformance or security qualification.
