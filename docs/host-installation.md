# Host Installation

`bin/install_nvim.sh` is the public installer for MkChad host launchers. Host
`container_tools` is installed separately from the deployment-selected source
checkout through normal CMake configure, build, and install commands. The
launcher installer accepts no source, archive, or package-identity inputs.

## Host Launcher Recovery

Use the public installer directly when an existing MkChad host launcher is
missing, damaged, or unable to return valid lifecycle status. Run these commands
from the trusted `msk_containers` checkout whose launcher revision should be
installed:

```bash
recovery_dir=$(mktemp -d "${TMPDIR:-/tmp}/mkchad-launcher-recovery.XXXXXX")
chmod 700 "$recovery_dir"
bin/install_nvim.sh --check --recovery-dir "$recovery_dir"
bin/install_nvim.sh --recovery-dir "$recovery_dir"
```

On an ACL-managed HPC system where the exact `$HOME` root is root-owned or
group-writable, explicitly enable the deployment trust profile for both manual
invocations:

```bash
MKCHAD_TRUST_GROUP_WRITABLE_ROOTS=1 bin/install_nvim.sh --check --recovery-dir "$recovery_dir"
MKCHAD_TRUST_GROUP_WRITABLE_ROOTS=1 bin/install_nvim.sh --recovery-dir "$recovery_dir"
```

The profile applies only to `$HOME`: it permits root or current-user ownership
and group write while still rejecting world write. Existing strict checks on
`.local`, `.local/bin`, outputs, locks, and recovery state remain in force. Use
it only when every group-class or ACL writer on `$HOME` is trusted.

If a supported filesystem presents directory ownership or write modes that
cannot satisfy even that scoped profile, the operator may explicitly disable
directory ownership and write-mode policy for one manual invocation:

```bash
bin/install_nvim.sh --no-directory-trust-checks --check --recovery-dir "$recovery_dir"
bin/install_nvim.sh --no-directory-trust-checks --recovery-dir "$recovery_dir"
```

This option treats every writer able to replace entries in `$HOME`, `.local`,
`.local/bin`, or the recovery directory as trusted for that invocation. It does
not permit directory symlinks or non-directories, unsafe output types or owners,
foreign-owned locks, or a recovery directory whose mode is not `0700`. Prefer
the narrower `MKCHAD_TRUST_GROUP_WRITABLE_ROOTS=1` profile whenever it works.

`--check` performs a read-only preflight. Apply records every replaced launcher
in the private recovery directory. Retain that directory until
`~/.local/bin/mkchad-opencode-server status --json` returns exactly one valid
JSON document and the interrupted deployment succeeds. This procedure does not
install or replace `container_tools`.

## Container Tool Override

Host launchers normally resolve `ct_*.sh` tools from the complete package in
`~/.local/bin`. Set `CT_ROOT` to choose another complete package `bin/`
directory:

```bash
CT_ROOT=/opt/container-tools/bin mkchad
```

`CT_ROOT` must be an absolute complete package `bin/` directory containing
`container-tools` and all five compatibility scripts. Raw checkouts and partial
packages fail without falling back to co-located tools. An unset or empty
`CT_ROOT` preserves co-located lookup. The override affects only container-tool
dispatch, not MkChad launchers, bootstrap scripts, image lifecycle commands, or
configuration, cache, state, and persistent-instance paths.

## Persistent MkChad Profile

`nvim`, `nvim_shell`, `mkchad`, and host `mkchad-opencode-server` select
SingularityCE before Apptainer when both are installed. All four launchers use
one persistent container profile: they bind the writable npm base and an
external `XDG_STATE_HOME` at the same path, inject the same MkChad XDG
environment, and run `mkchad-container-bootstrap` so the image selects its
architecture and Node-major npm prefix before the payload starts. Payload
command, environment, and arguments do not select a separate persistent
instance.

The shared profile forms its identity from `$HOME` rather than the caller's
working directory, preventing caller-directory automatic mounts from creating
a different persistent instance. The bootstrap restores each payload's caller
working directory before execution, so relative editor paths retain their
normal meaning when that directory is visible through the common mount plan.
Generic `nvim` applies the caller's nonempty `NVIM_APPNAME` only inside its
payload; when unset or empty it starts generic Neovim. `nvim_shell` similarly
removes the profile's MkChad app name before starting `/bin/bash`. With no
arguments it starts an interactive shell; otherwise it forwards arguments such
as `-c COMMAND` without changing the persistent profile identity.
`mkchad-opencode-server status` remains a foreground diagnostic path and does
not share or create a persistent instance. Its host evidence reports the
selected runtime family and the identity of the exact selected executable.

### Managed OpenCode database selection

A non-empty `OPENCODE_DB` is explicitly forwarded into the container by all four
persistent launchers and by foreground `mkchad-opencode-server status`. It is a
payload setting, not a separate persistent-instance identity. Relative filenames
resolve under OpenCode's XDG data directory; unset/empty caller values explicitly
clear a previous instance selection, and the bootstrap removes the empty bridge
before invoking native OpenCode. Absolute paths must already be
visible through the ordinary mounts. No extra database bind or file operation is
performed. For the authoritative history selected by the current stable release:

```bash
OPENCODE_DB=opencode-stable.db mkchad-opencode-server start
```

Alternatively set `"database": "opencode-stable.db"` beside `password` in the
existing protected mode-0600
`${XDG_CONFIG_HOME:-$HOME/.config}/mkchad/opencode-server.json`. A non-empty
environment value overrides the file. This requires the corresponding MkChad
lifecycle revision, not just updated shell launchers. Omission preserves native
database selection; neither mechanism renames, migrates or merges history.
Stop an existing backend before intentionally changing its database and restart
clients to reload settings. These are managed-launcher settings, not native
`opencode.jsonc` fields.

### NVIDIA GPUs

Host `mkchad`, `nvim`, `nvim_shell`, and `mkchad-opencode-server` launches default
to `MKCHAD_GPU=nvidia`. The shared profile passes `--ct-gpu nvidia` to
container-tools, which places the native `--nv` option after `instance start`
and `exec`. Foreground server `status` uses the same selection. Set
`MKCHAD_GPU=none` for an explicit CPU-only launch:

```bash
MKCHAD_GPU=none mkchad
MKCHAD_GPU=none nvim_shell
MKCHAD_GPU=none mkchad-opencode-server status --json
```

For a CPU-only host, add `export MKCHAD_GPU=none` to your shell configuration.
Only `none` and `nvidia` are valid; an empty or unknown value fails before
container dispatch. Generic container-tools commands still default to `none`.
Do not use `CT_SINGULARITY_ARGS=--nv`: that escape hatch precedes the runtime
subcommand and does not select the managed GPU profile.

NVIDIA and CPU profiles have different identities, so a GPU launch cannot
reuse an existing CPU-only instance. Switching modes leaves the other instance
running. Keep the same mode for editors and their managed server; switching a
running service requires stopping it with its original mode before starting it
with the new mode. This option changes new launches, not an already-running
container or server.

Install the matching host container-tools revision before the updated launchers;
older helpers reject `--ct-gpu`. Rebuild images from the updated Dockerfile pins
to include the same helper support inside the image. NVIDIA device visibility
and host driver-library binding are provided by SingularityCE/Apptainer;
runtime errors propagate without CPU fallback. CPU-only hosts may warn about
missing NVIDIA devices/libraries unless opted out. This option neither allocates
a GPU nor installs a CUDA toolkit; follow scheduler allocations on cluster
hosts. After deployment, validate on an allocated NVIDIA host, for example:

```bash
nvim_shell -c 'nvidia-smi'
```

## Selected OpenCode v2 Qualification

The existing persistent profile can launch the explicitly selected
`2.0.26-mkchad.0` foreground `serve` backend from its writable
`linux-x64-node24` npm prefix. An operator-run, coordinator-reviewed native CPU
proof passed all 15 checks using the reviewed base SIF and exact U3 candidate;
no production wrapper change was needed. Caller payload cwd, detached backend
cwd and published launch context have distinct contracts.

See [OpenCode v2 qualification](opencode-v2-qualification.md) for exact image,
package, source and runtime identities, evidence scope, maintained opt-in test
commands and cleanup protocol. Source-only package admission is distinct from
the observed runtime capability in that proof. Container package pins remain v1
until U30's final-image and architecture work; this CPU proof does not qualify
GPU, ARM64, live adoption, or final-image deployment.

## Release Deployer Handoff

The schema-2 deployer calls the pinned `msk_containers` checkout with a fresh,
private mode-`0700` directory for launcher preflight and apply:

```bash
bin/install_nvim.sh --check --recovery-dir /private/deployment-recovery
bin/install_nvim.sh --recovery-dir /private/deployment-recovery
```

`--check` validates launcher outputs without creating target paths. Recovery is
private and records replaced launcher bytes. Release deployment independently
checks out its pinned `container_tools` component, installs it beneath
`${HOME}/.local` with CMake, and verifies its compile-time JSON identity.

## Image Construction

The architecture image-build scripts invoke Docker Buildx or
SingularityCE/Apptainer directly. Dockerfiles build their reviewed,
full-commit-pinned `container-tools` checkout with CMake and install it under
`/opt/msk/container-tools`; SIF definitions only convert the corresponding
Docker archive. Image construction never selects a host `container-tools`
package, `CT_ROOT`, archive, or package identity file.

To build an x86 or aarch64 SIF without first loading the intermediate image
into the local Docker daemon, run the direct archive exporter:

```bash
bash nvim/x86/nvim_container_x86_build_direct_sif.sh
bash nvim/aarch64/nvim_container_aarch64_build_direct_sif.sh
```

Each direct builder exports its architecture's Docker archive beside the script
for the existing SingularityCE/Apptainer conversion, bypassing both Docker
`--load` and `docker save`; the archive stays in place after the build. The
produced SIF is named from the full source-checkout HEAD commit:
`nvim_container_x86_g<FULL_SHA>.sif` or
`nvim_container_aarch64_g<FULL_SHA>.sif`.

The original builders retain the daemon-image workflow:

```bash
(cd nvim/x86 && bash ./nvim_container_x86_build.sh)
(cd nvim/aarch64 && bash ./nvim_container_aarch64_build.sh)
```

## Writable npm Cleanup

`nvim_clear_npm_global` removes the complete host-side writable npm root at
`~/.local/share/msk_containers/npm-global`, including every architecture and
Node-major prefix. Stop MkChad editors and the managed OpenCode service before
running it. The next launch recreates the root, and command resolution falls
back to the immutable packages in the active image until packages are installed
there again.

```bash
nvim_clear_npm_global --dry-run
nvim_clear_npm_global
```

The command accepts no path override. It refuses symbolic, foreign-owned, or
group/world-writable managed paths and preserves sibling data under
`~/.local/share/msk_containers`.

## Transported Images

For a raw image outside its source checkout, the image installer requires its
exact source revision:

```bash
nvim/bin/install_nvim_container --source-revision FULL_40_CHARACTER_SHA IMAGE
```

The schema-2 deployer first invokes the same interface with `--dry-run`, then
runs apply only after complete preflight. Managed image names retain their
existing validation and do not accept a source revision override.

## Selected-Root Runtime Evidence

`tests/container_tools_selected_root_runtime_test.sh` is the parent-side
selected-root evidence harness. Its deterministic `--self-test` delegates the
closed `container-tools.runtime-evidence/v1` report and exact-cleanup checks to
the finalized `container_tools` child, then verifies the expected host and
in-container package identities, matching product major, and image digest. Its
fake Cargo, Slurm, and alternate-root repair cases prove the parent admission
and exact-once dispatch boundary only.

```bash
bash tests/container_tools_selected_root_runtime_test.sh --self-test
```

`--run-native` refuses cross-major package identities before it probes a
candidate, and returns `77` when the requested local runtime or immutable image
candidate is unavailable. It does not claim Bash parity or final-image
operability: the child runner still requires the retained image and a
release-specific selected-root runner before either claim can be accepted.
