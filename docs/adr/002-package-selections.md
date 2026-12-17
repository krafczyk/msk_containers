# ADR 002: Neovim Container Package Selections

- Status: Accepted
- Date: 2026-07-16
- Dependency refresh: 2026-10-10
- MkChad runtime alignment: 2026-12-10

## Context

The Neovim container is a Fedora-based development environment built for
x86_64, aarch64, and ppc64le. It supplies Neovim, language runtimes, language
servers, build tools, OpenCode, and supporting command-line tools. The image is
used both interactively and to verify MkChad and Neovim plugin behavior.

The package list has grown incrementally across three architecture-specific
Dockerfiles. Without a central record, it is difficult to determine why a tool
is present, which architecture receives it, or whether a new package duplicates
an existing capability.

This ADR records every package or software component selected directly by the
Neovim Dockerfiles. It does not enumerate transitive RPM, pip, LuaRock, npm, or
source-build dependencies because those are resolved by external package
managers and can change without a direct repository decision.

## Decision

Maintain the package selections below. New direct dependencies must be added to
this ADR, or supersede it, when their purpose or version policy differs from an
existing selection.

Keep the x86_64 and aarch64 images at functional parity: they use the same
Fedora release, direct package selections, language-tool versions, Neovim
version, and browser/agent tooling. Architecture-specific archive names and
build workarounds may differ, but they must produce the same user-facing tool
surface. PPC64LE remains an explicitly constrained target where upstream
artifacts are unavailable.

The architecture markers used below are:

- All: x86_64, aarch64, and ppc64le.
- x86: x86_64 only.
- ARM: aarch64 only.
- PPC: ppc64le only.

## Fedora Base Images

| Architecture | Base selection | Reason |
| --- | --- | --- |
| x86_64 | Docker Official Fedora 43 image index, `docker.io/library/fedora:43@sha256:762d73ba1c455232b0272c5d445a34f36c4b9f421cbc05ce8102552325b6a222` | Provides a repeatable development baseline and current development packages from the Docker Official Image program. |
| aarch64 | The same Docker Official Fedora 43 image index and digest | Uses the same release and image index as x86_64 so package selections remain aligned. |
| ppc64le | Fedora Rawhide | Provides package availability for the less common Power architecture, but currently follows a floating base. |

The maintained x86_64 and aarch64 images use the Docker Official Image instead
of the Fedora image hosted at `quay.io/fedora/fedora`. Quay garbage-collected
older Fedora 43 indexes or child manifests shortly after its rolling tag moved,
making otherwise immutable pins unavailable and breaking historical builds. The
Docker Official reference retains the release tag for human context while the
index digest fixes the selected content and its platform manifests.

The retention assumption is that Docker Official Image indexes, child
manifests, and blobs remain content-addressable after a rolling tag advances.
As of 2026-08-05, the current selection and sampled older Fedora indexes from
December 2025, February 2026, and April 2026 remained resolvable from Docker
Hub. That operational history is materially stronger than the observed Quay
behavior, but it is not a contractual retention guarantee. The credential-free
`tests/fedora_base_availability_test.py` check resolves the pin through the
Docker Registry API, verifies its digest, requires Linux amd64 and arm64 index
entries, fetches both child manifests, and checks every referenced config and
layer blob without following registry redirects. A failed check blocks a repin
or release investigation; silently replacing the digest does not.

To update the base selection:

1. Inspect `docker.io/library/fedora:43` with
   `docker buildx imagetools inspect docker.io/library/fedora:43` and confirm
   that the reviewed index contains Linux amd64 and arm64 images.
2. Replace the index digest in both maintained Dockerfiles in the same change.
   Keep the references identical and retain the `fedora:43` release context.
3. Update this table, then run `bash tests/nvim_container_tooling_test.sh` and
   `python3 tests/fedora_base_availability_unit_test.py`, followed by the live
   `python3 tests/fedora_base_availability_test.py` check.
4. Complete one x86_64 and one aarch64 build from the new pin before release.
   Use the architecture build scripts so Docker Buildx uses its native cache
   and storage behavior.

The operating-system entries below are direct DNF install operands. Most are
Fedora package names, but DNF may satisfy an executable capability such as
`pgrep` or `clangd` through its provider package.

## Build and Source Management

| Packages | Architectures | Reason |
| --- | --- | --- |
| `git` | All | Clones Neovim, LuaJIT, Lua Language Server, JDTLS, and source-installed Python packages; also supports normal development workflows. |
| `wget`, `curl` | All | Download source archives and metadata. `curl` is used directly by the Dockerfiles; `wget` remains available for interactive development and upstream installers. |
| `gcc`, `gcc-c++`, `clang` | All | Compile C and C++ dependencies, LuaJIT, Neovim, native Python extensions, and other source packages. Clang also satisfies the `CC=clang` runtime selection in each container definition. |
| `make`, `cmake`, `ninja-build` | All | Provide the build systems used by LuaJIT, Neovim, Lua Language Server, and native dependencies. |
| `libstdc++-static` | All | Supplies static C++ runtime objects required by source builds that produce self-contained tooling. |
| `redhat-rpm-config` | All | Supplies Fedora compiler and linker configuration expected when building native Python and RPM-oriented source packages. |
| `rust`, `cargo` | All | Support Rust-based development tools and source installation of selected Rust utilities, including StyLua. |
| `zip`, `unzip`, `tar` | All | Extract and create the archive formats used by downloaded toolchains, language servers, and development workflows. |
| `gettext` | All | Provides translation and message-catalog tooling used by the Neovim build. |

## Container-Tools Build Prerequisites

The x86_64 and aarch64 Fedora 43 images select the following direct RPMs from
the Fedora 43 package/update stream. They provide complementary full-root
backends and the native musl toolchain required to build `container-tools`
inside the image. PPC64LE uses its native GCC toolchain with `glibc-static`.

| Package | Architectures | Version/source policy | Purpose |
| --- | --- | --- | --- |
| `bubblewrap` | x86, ARM | Fedora 43 package/update stream | Provides the mount-namespace full-root backend. |
| `libtalloc-devel` | x86, ARM | Fedora 43 package/update stream | Provides the talloc development interface required to build PRoot. |
| `pkgconf-pkg-config` | x86, ARM | Fedora 43 package/update stream | Provides explicit PRoot build dependency discovery. |
| `musl-gcc` | x86, ARM | Fedora 43 package/update stream | Provides the native musl compiler wrapper for static C11 executables. |
| `musl-devel` | x86, ARM | Fedora 43 package/update stream | Provides native musl headers and development metadata. |
| `musl-libc-static` | x86, ARM | Fedora 43 package/update stream | Provides the native static musl C library. |
| `glibc-static` | PPC | Fedora Rawhide package stream | Provides static glibc objects for the PPC64LE container-tools package. |

## Container-Tools Image Build

Every maintained Dockerfile owns the `container-tools` source selection. It
clones `https://github.com/krafczyk/container_tools.git`, checks out a reviewed
full commit, verifies detached `HEAD`, then configures, builds, and installs the
static executable with CMake under `/opt/msk/container-tools`. All maintained
architectures select `759ca253ddf88ac6159195b4557eb1040cccd8f0`;
x86_64 and aarch64 use `musl-gcc`, while PPC64LE uses GCC and `glibc-static`.
Each Dockerfile verifies the compiled human and JSON version identity,
including its source commit and `ct-mount-plan-v1` grammar, before removing its
temporary source and build directories.

This revision retains explicit `--ct-gpu none|nvidia` support and includes the
PRoot child-stdio/null-device fixes and backend-fallback diagnostics already
selected by the host's nested tools checkout. Foreground and persistent
SingularityCE/Apptainer launches retain mode-separated instance identity.
MkChad host launchers select NVIDIA by default and accept
`MKCHAD_GPU=none` for CPU-only operation. Native runtimes supply host device and
driver-library bindings; this selection adds no CUDA toolkit or GPU allocation.

This selection also applies explicit absolute `--exclude-path` options from
`ct_mount.conf` and `MOUNT_DETECTOR_ARGS` before automatic host projection
resolves or traverses excluded trees, including on cold startup after reboot.
Projection cache identity includes that exclusion policy. This avoids the
observed Delta `/infinia` metadata stall despite an existing detector exclusion;
it does not repair the underlying `redfs` mount. Local verification passed all
41 static musl CTests and focused mount/projection ASan/UBSan tests. Image
rebuilds, non-x86 execution, and real Delta launch qualification remain pending.

This revision adds best-effort per-invocation startup evidence beneath
`${XDG_DATA_HOME:-$HOME/.local/share}/container_tools/startup_logs/`.
Redacted JSONL events distinguish projection filesystem work, layout rejection,
backend probes, and fallback decisions; raw backend output and payload arguments
are not retained. `CT_STARTUP_LOG=0` disables recording and
`CT_STARTUP_LOG_DETAILS=1` opts into exact path breadcrumbs. Logging uses existing
writable directories without ownership/mode admission or permission repair;
recording failures warn without refusing startup. Synchronous filesystem stalls
remain possible. Verification passed all 47 static musl CTests and 9 focused
Clang ASan/UBSan tests, including closed standard streams, file-size limits,
write failures, interruptions, and preservation of the layout timeout budget.
No image rebuild, deployment, or real Delta validation was performed.

The installed `bin/` directory is near the front of the image `PATH`. No image
build script resolves, bootstraps, stages, or invokes a host `container-tools`
executable, including through `CT_ROOT`. Docker Buildx and
SingularityCE/Apptainer run directly with their native cache and temporary
storage behavior; this repository does not inject cache arguments or prune those
native resources.

SingularityCE/Apptainer definitions only convert their architecture-matched
Docker archive. They perform no second installation, package verification, or
identity-file creation, and inherit the Docker image's installed executable and
`PATH`.

PRoot is built from its upstream Git repository rather than downloaded as a
binary. Both maintained Dockerfiles clone
`https://github.com/proot-me/proot.git`, detach at the exact root revision,
verify that `HEAD`, the `lib/uthash` gitlink, and the checked-out
`lib/uthash` submodule all match the selections below, and initialize no other
submodules. This avoids mutable branch inputs, recursive source expansion, and
source archives without Git provenance. CARE, QEMU, and other PRoot utilities
are not built or installed.

| Component | Architectures | Version/source policy | Purpose |
| --- | --- | --- | --- |
| PRoot | x86, ARM | Release `v5.5.0`, root commit `25dc6a3134891f98a79f57ce1c2c1b23ff15cad1` | Provides the ptrace-backed full-root fallback when the host policy does not permit Bubblewrap. |
| PRoot `lib/uthash` | x86, ARM | Required gitlink and checked-out submodule commit `e493aa90a2833b4655927598f169c31cfcdf7861` | Provides PRoot's required hash-table header dependency. |

The verified build checkout is staged at `/tmp/proot`. Each image builds only
the `proot` target, installs the executable under `/opt/msk/proot`, and exposes
it through `/usr/bin/proot`. The isolated prefix retains the applicable upstream
PRoot and `lib/uthash` license material. Image construction also starts both
backend commands and compiles, inspects, and runs a temporary static C11 program
with the native musl toolchain before removing the checkout and smoke artifacts.

## Shell and Command-Line Utilities

| Packages | Architectures | Reason |
| --- | --- | --- |
| `zsh` | All | Supplies the interactive shell expected by the MkChad environment. |
| `which` | All | Supports executable discovery in scripts and interactive diagnostics. |
| `ripgrep` | All | Supplies fast recursive text search used by Neovim plugins and development agents. |
| `ShellCheck` | All | Supplies the `shellcheck` static analyzer used to verify the repository's Bash launchers, installers, container tools, and tests. |
| `jq` | x86, ARM | Supports machine-readable JSON inspection in development and integration workflows. It is not currently selected in the PPC Dockerfile. |
| `gh` | x86, ARM | Supplies the GitHub CLI used by repository and Sprint Loop CI workflows. |
| `pgrep`, `procps-ng` | x86, ARM | Supply process discovery and process-inspection commands used by server lifecycle and diagnostic workflows. `pgrep` is an executable capability provided by `procps-ng`, so the two DNF operands are redundant but recorded as written. |
| `iproute`, `lsof` | x86, ARM | Supply network/interface and open-file diagnostics for local OpenCode server troubleshooting. |
| `time` | x86, ARM | Supplies GNU `/usr/bin/time`, including verbose resource accounting with `-v`. |
| `hyperfine` | x86, ARM | Provides repeatable command-level benchmarks with warmup and statistical reporting. |
| `strace` | x86, ARM | Attributes startup, subprocess, filesystem, and other system-call behavior. Attaching to an existing process remains subject to the runtime's ptrace policy. |
| `perf` | x86, ARM | Provides Linux CPU sampling and hardware/software performance counters. Counter access remains subject to the host's `perf_event_paranoid` policy. |
| `sqlite` | x86, ARM | Supplies the SQLite CLI for database inspection, query-plan analysis, and index investigation. |
| `openssh-clients` | x86, ARM | Supplies `ssh` for browser and server verification that reaches a remote service through an explicit SSH tunnel. |
| `xdg-utils` | x86, ARM | Supplies `xdg-open`, the default Linux URL-handler interface used by Neovim's `vim.ui.open()` path. |
| `age` | x86, ARM | Supplies `age` and `age-keygen` for whole-file encrypted configuration capture, materialization, and host/recovery recipient provisioning. |
| `ffmpeg-free` | All | Supplies the `ffmpeg` CLI used by Compound Engineering media analysis and artifact extraction. The Fedora build intentionally provides the distribution's codec-limited free variant. |

The x86 and ARM images intentionally provide the same shell and diagnostic tool
set. PPC64LE remains narrower where its base repositories or upstream artifacts
do not provide the selected tools.

## Fedora Managed Authoring Tools

`shfmt` and `uv` are Fedora 43 package/update stream selections, not immutable
exact-version runtime pins. Current Fedora evidence is shfmt 3.7.0 and uv
0.11.32, but a future `dnf update` may advance either package.

| Package | Architectures | Version/source policy | Purpose |
| --- | --- | --- | --- |
| `shfmt` | x86, ARM | Fedora 43 package/update stream | Formats shell source during authoring and testing. |
| `uv` | x86, ARM | Fedora 43 package/update stream | Provides the Python package and project manager for authoring and testing. |

## Locale Support

| Packages | Architectures | Reason |
| --- | --- | --- |
| `glibc-locale-source`, `glibc-langpack-en`, `glibc-gconv-extra` | All | Build and provide the `en_US.UTF-8` locale used by Neovim, language servers, and development tools. |

Each image generates `en_US.UTF-8` with `localedef` after these packages are
installed.

## Python Runtime and Development

| Packages | Architectures | Reason |
| --- | --- | --- |
| `python3` | All | Provides the Python runtime used by editor integrations, language tooling, and project development. |
| `python3-devel` | All | Supplies Python headers needed to compile native extensions. |
| `python3-pip` | All | Installs the selected Python packages into the image. |
| `python3-virtualenv` | All | Supports isolated project environments and clean-install verification. |
| `libffi-devel` | All | Supplies FFI headers required by Python packages and native integrations. |
| `openssl-devel` | All | Supplies TLS and cryptographic headers for native Python and service integrations. |
| `memray` | x86, ARM | Supplies Fedora's Memray CLI and Python allocation profiler for peak-memory and allocation analysis. |

The Dockerfiles directly install these Python packages with pip:

| Python package | Architectures | Version policy | Reason |
| --- | --- | --- | --- |
| `pydantic` | All | Tracks the upstream `main` branch | Provides typed data validation used by Python development and provider tooling. This floating source should be pinned separately for reproducible builds. |
| `openai` | All | Unpinned | Provides the OpenAI Python client for provider-facing development and scripts. |
| `jedi` | All | Unpinned | Provides Python completion and static-analysis support. |
| `pynvim` | All | Unpinned | Provides the Python client and remote-plugin integration for Neovim. |
| `python-lsp-server[all]` | All | Unpinned, including its `all` extra | Provides a Python language server and its complete optional analysis, formatting, and linting feature set. |
| `jsonschema` | All | `>=4.23,<5` | Provides Draft 2020-12 JSON Schema validation for OpenCode and Compound Engineering structured artifacts while remaining within the compatible major release. |
| `selenium` | x86, ARM | Pinned to `4.51.0` | Provides Python WebDriver browser automation against the version-aligned Fedora ChromeDriver. |
| `py-spy` | x86, ARM | Unpinned | Provides low-overhead Python sampling. Attaching to an existing process remains subject to the runtime's ptrace policy and may require `SYS_PTRACE`. |

The broad and floating pip selections favor a batteries-included interactive
environment over a minimal or fully reproducible Python dependency closure.

## Node.js and npm Packages

Node.js is downloaded from nodejs.org rather than installed through DNF so each
architecture can use an explicitly selected upstream build.

| Architecture | Node.js version | Archive architecture |
| --- | --- | --- |
| x86_64 | `24.21.0` | `linux-x64` |
| aarch64 | `24.21.0` | `linux-arm64` |
| ppc64le | `20.19.3` | `linux-ppc64le` |

The maintained images follow the Node.js 24 LTS line rather than changing Node
major during this refresh, preserving the writable `node24` npm-prefix identity.

The following npm packages are installed globally into the immutable image
baseline:

| npm package | Architectures | Version policy | Reason |
| --- | --- | --- | --- |
| `neovim` | All | Unpinned | Provides the Node.js client used by Neovim remote plugins and integrations. |
| `basedpyright` | All | Unpinned | Provides Python type checking and language-server support. |
| `agent-browser` | x86, ARM | Pinned to `0.39.0` | Provides the browser-driving CLI used by Compound Engineering browser testing, dogfood, debugging, and visual-polish workflows on both Node.js 24 images. |

## Bun Authoring Runtime

Bun is a separately owned source authoring and testing runtime for x86_64 and
aarch64. It is not required for normal OpenCode runtime: OpenCode continues to
use its separately verified release tarball and is not built or installed with
Bun in the image.

The Dockerfiles download Bun `1.4.2` from the published upstream GitHub release
`bun-v1.4.2` over HTTPS with the failure-preserving curl options used for other
verified releases. Each archive is verified with its pinned SHA-256 before
extraction. The image installs the binary at `/opt/msk/bun/bin/bun` and exposes
`bun` and `bunx` through `/usr/bin` symlinks.

| Architecture | Release asset | SHA-256 |
| --- | --- | --- |
| x86_64 | `bun-linux-x64.zip` | `36368faef7527875d5ffa52e53cd48021741f2a83eb6208a8dd64068d422a913` |
| aarch64 | `bun-linux-aarch64.zip` | `54328bbc2d9c8e0c9f892c544d66c57a83b84139e34909e5ee81758f1ac8fda7` |

The selected bytes agree with upstream `SHASUMS256.txt` and GitHub asset digests.
The release is not marked immutable by GitHub; the fixed archive hashes make a
subsequent asset replacement fail verification rather than silently change the
image input.

At runtime, MkChad bind-mounts an architecture-neutral writable npm parent at
`/opt/msk/npm-global`. MkChad derives a Node platform/architecture/major key
such as `linux-x64-node24` during editor initialization. The main `mkchad`
launcher passes that parent as `MSK_NPM_GLOBAL_BASE` and does not use the
container-tools bootstrap hook, so MkChad Lua selects and publishes the child
once as `MSK_NPM_GLOBAL_ROOT` and `NPM_CONFIG_PREFIX`. `nvim_shell` and
host-launched standalone OpenCode flows use the generic bootstrap hook to make
the same selection before their payload; in-container server children inherit
the editor-selected environment. Every entry point therefore selects the same
writable child ahead of the immutable baseline without repeating the Node key or
mixing incompatible Node or architecture artifacts. The PPC image can use
compatible side-installed Node tools, but OpenCode itself remains unavailable
there without an upstream PPC64LE release.

## Verified OpenCode Release

The x86 and ARM images install the public MkChad OpenCode release
`2.5.1-mkchad.2`, tagged at commit `52b6903f6f9fdad824f2ff16c033b2c69051aabf`.
The Dockerfiles download only the architecture-specific GitHub release tarball
over HTTPS with failure-preserving curl options, verify its pinned SHA-256 before
global npm installation, and require `opencode --version` to equal the release
version.

| Architecture | Release asset | SHA-256 |
| --- | --- | --- |
| x86_64 | `opencode-ai-2.5.1-mkchad.2-linux-x64.tgz` | `ada2548a66150ba6f4637b3dde3e325e1eb9987115a3f2d634af9af27e8ee012` |
| aarch64 | `opencode-ai-2.5.1-mkchad.2-linux-arm64.tgz` | `5cd11caf5eabce03a3c879c9a9b3b4e030849010a7eded88e7b84750e9af1292` |

Both downloaded release archives match the release's `SHA256SUMS` and GitHub
asset digests. Their package metadata and binary digests were also checked.
The immutable `.2` release restores the shared native TUI capture interface
required by the direct session-controls adapter; `.1` lacks that interface.
Both native build/install/version/updater gates passed in the release workflow.
The downloaded x64 package also passed all five controls in an isolated real
TUI with retained history and no additional provider work. ARM64 control parity
and live deployment remain separate qualification.
The selected release preserves MkChad's native-v2 integrations and
`compaction.max_tokens`; Schumann's source configuration selects 500000 with
native `buffer`/`keep.tokens` settings.
These package pins define future container build inputs, not a completed
Docker/SIF build, ARM execution trial, or live installation. The admitted base
SIF remains at its historical v1 identity; the developer's separately pinned
writable-prefix runtime supplies v2 until a new image is built and qualified.

The verified package is installed in the embedded Node.js global prefix beneath
`/nvim`, which is an immutable image baseline. At runtime,
`/opt/msk/npm-global/<arch-node>/bin` remains earlier on `PATH`; an explicit
user `npm install -g` of a reviewed GitHub release tarball therefore overrides
the baseline without deleting or overwriting persisted user packages. The
packaged release disables OpenCode's automatic and explicit upstream self-update
paths, so application-driven updates cannot bypass that reviewed user action.
OpenCode does not publish a Linux PPC64LE binary, so the PPC image intentionally
omits it rather than carrying an unverified source-build path.

## Local OpenCode v2 Candidate Images (U30)

The records below describe historical U29/U30 candidates, not the current
published-release selection above. The
[`v2.0.26-mkchad.1` package release](https://github.com/krafczyk/opencode/releases/tag/v2.0.26-mkchad.1)
is now available; the local candidate hashes below retain their original U29
build identities and are not interchangeable with the later release-CI bytes. The separate
`nvim/stage_opencode_candidate.py` recipe takes an explicit local U29 tarball and
architecture, verifies it against `nvim/opencode-candidates.json`, and stages a
fresh external Docker context. It retains the maintained architecture Dockerfile
through its existing Fedora, library, Node and container-tools builds; only the
final release-download/install block and component manifest become candidate
selections. No additional software, runtime or library is selected.

| Architecture | Local selection | Package SHA-256 | Existing package execution evidence |
| --- | --- | --- | --- |
| x86_64 | `opencode-ai-2.0.26-mkchad.1-linux-x64.tgz` | `95fefe0fefb54a5e83ff2a05da8ee72da0c42c2be7444a3e956e204d6c756101` | Native x64 U29 package proof |
| aarch64 | `opencode-ai-2.0.26-mkchad.1-linux-arm64.tgz` | `f73e30947a38c6f624dfaf74b2af1c75b877cd9e6cd5d8707fe35105d6b2729f` | Operator-selected Docker-emulated ARM64 U29 proof; not native hardware |

Both candidates are compiled Bun `1.4.2`/glibc, full version
`2.0.26-mkchad.1`, integrated source commit
`c0f406d5532e1751a1becca47389de157c03c2b6`. Their measured build trees differ:
x64 `eda3681f6e69bc64977cc9ec817ad1bfbd40d238`, ARM64
`c9b6fa8cff0bc36066cb69ac1e30052a28920d02`; U29 recorded the reviewed
post-build tooling/test/documentation deltas. Embedded web SHA-256 is
`3c09c4df16575662df1752927f82935e045039fbbb6d5c26e4f020e32287b8b2`.
Exact binary/helper pins and execution-profile labels are in the candidate
selection file. Package capability metadata remains `source-only`.

The generated build installs the local tarball offline into the embedded Node
prefix with npm scripts disabled, verifies the Node platform/architecture/major,
prefix, selected executable, binary hash and full version, and copies a generated
candidate manifest plus selection record. These build checks run only when an
operator actually builds the context. A staged context is not an image digest,
native library/helper proof, TLS proof or GPU qualification. PPC64LE is excluded.
Writable npm-prefix precedence, shared persistent profiles and CPU/NVIDIA modes
remain supported; incompatible inherited root/prefix selections now explicitly
refuse before payload execution rather than silently changing selection.

See [the owning qualification guide](../opencode-v2-qualification.md#u30-exact-local-candidate-images)
for builds, native prerequisites and evidence limitations. Historical candidate
evidence does not qualify images built from the current release pins.

## Java and JDTLS

| Packages | Architectures | Reason |
| --- | --- | --- |
| `java-21-openjdk-devel` | All | Provides the Java 21 runtime and compiler required by Java development and JDTLS. |
| `java-21-openjdk-jmods` | All | Provides Java module files required when building or running modular Java tooling. |
| `maven` | All | Supports Java project development and Maven-based editor workflows. The JDTLS source builds use their repository-owned `mvnw` wrapper rather than this Fedora package. |

JDTLS is installed separately from Fedora packages:

| Architecture | Selection | Reason |
| --- | --- | --- |
| x86_64 | Eclipse JDTLS milestone `1.61.0` archive | Uses an identified milestone and verifies the downloaded archive checksum before extraction. |
| aarch64 | Eclipse JDTLS milestone `1.61.0` archive | Uses the same architecture-neutral Java artifact and checksum verification as x86_64. |
| ppc64le | Current default branch of `eclipse-jdtls/eclipse.jdt.ls` | Builds JDTLS for an architecture without the selected x86 archive path. |

The PPC selection is floating and should be pinned when a validated revision is
identified.

JDTLS `1.61.0` still requires Java 21 at minimum, so the existing Java package
selection and `JAVA_HOME` remain compatible.

## Neovim Native Dependencies and Tools

| Packages | Architectures | Reason |
| --- | --- | --- |
| `libvterm`, `libvterm-devel` | All | Provide the terminal-emulation library and headers used by Neovim. |
| `msgpack`, `msgpack-devel` | All | Provide MessagePack runtime support and headers used by Neovim RPC. |
| `clangd` | All | Provides C and C++ language-server support in the editor. DNF resolves this executable capability through its Fedora provider package. |
| `xclip` | x86, ARM | Integrates Neovim with X11 clipboard commands. |
| `xsel` | PPC | Provides the equivalent X11 clipboard integration selected for PPC64LE. |

## Lua Verification Tooling

| Tool | Architectures | Version policy | Reason |
| --- | --- | --- | --- |
| LuaRocks | All | Fedora base version | Installs and manages Luacheck and its Lua dependencies. |
| StyLua | All | Cargo crate pinned to `2.5.2` with `--locked` | Provides deterministic Lua formatting and `stylua --check`. The `luajit` feature accepts Neovim's LuaJIT syntax, and source compilation avoids architecture-specific binary availability. |
| Luacheck | All | LuaRock pinned to `1.2.0-1` | Detects undefined globals, unused values, and other Lua defects not covered by formatting. |

StyLua and Luacheck still require repository-owned configuration and documented
check commands. Installing them does not define a formatting or lint policy for
every Lua repository.

## Structural Search Tooling

| Tool | Architectures | Version policy | Reason |
| --- | --- | --- | --- |
| ast-grep | All | Cargo crate pinned to `0.50.0` with `--locked` | Provides the `ast-grep` syntax-aware structural search command used by implementation and review workflows. The crate is installed beneath `/opt/msk/ast-grep`, and only its long-form binary is linked into `/usr/bin`; its `sg` alias remains unexposed because Fedora already owns `/usr/bin/sg`. Source installation gives x86, ARM, and PPC the same selected tool where npm's prebuilt CLI does not support PPC. |

ast-grep `0.50.0` requires Rust 1.88 or newer and explicit opt-in for custom
language libraries. Follow its trust/revoke workflow for those libraries rather
than assuming a project configuration grants permission to load native code.

## Source-Built Neovim Stack

The following components are built or installed directly from upstream sources
rather than selected as Fedora packages.

| Component | Architectures | Version policy | Reason |
| --- | --- | --- | --- |
| OpenResty LuaJIT | All | Floating branch `v2.1-agentzh` | Provides a common LuaJIT-compatible runtime, including PPC64LE interpreter support. See ADR 001. |
| Neovim | x86, ARM | Tag `v0.12.6` | Provides the current stable editor patch and satisfies the Sprint Loop plugin's Neovim 0.12 minimum. |
| Neovim | PPC | Tag `v0.11.2` | Provides the currently validated PPC64LE editor baseline. It does not satisfy plugins that require Neovim 0.12. |
| Lua Language Server | x86, ARM | Tag `3.19.1` | Provides Lua diagnostics, completion, and language intelligence. ARM uses a modified build sequence because upstream tests fail under the cross-build environment. |
| Lua Language Server | PPC | Tag `3.15.0` | Provides the currently selected PPC64LE Lua language tooling. |

## Browser and Browser-Automation Tooling

Browser tooling is installed in both the x86 and ARM images. Both images use
Neovim 0.12 and Node.js 24, satisfying agent-browser's Node.js 24 requirement,
Playwright's Node.js 20-or-newer requirement, and Puppeteer `25.13.0`'s Node.js
`22.12.0`-or-newer requirement. PPC64LE remains excluded because it retains the
older runtime baseline and lacks the complete upstream browser-tool surface.

| Package or component | Version policy | Reason |
| --- | --- | --- |
| `chromium` | Fedora 43 security-update stream | Provides the interactive system browser and `/usr/bin/chromium-browser` for Neovim, Puppeteer, and direct browser tests. |
| `chromium-headless` | Same Fedora build as Chromium | Provides the minimal `/usr/lib64/chromium-browser/headless_shell` binary for dedicated headless-shell tests. |
| `chromedriver` | Same Fedora build as Chromium | Provides `/usr/bin/chromedriver` for Selenium and other WebDriver clients without a browser/driver version mismatch. |
| `xorg-x11-server-Xvfb` | Fedora base version | Provides a virtual X server for headed browser behavior in an environment without a physical display. |
| `google-noto-sans-fonts` | Fedora base version | Provides a deterministic general-purpose browser font for rendering and screenshot tests. |
| `google-noto-color-emoji-fonts` | Fedora base version | Provides deterministic color emoji rendering. |
| `nss-tools` | Fedora base version | Provides `certutil` for isolated NSS certificate databases used in private-CA browser tests. |
| `@playwright/test` | npm package pinned to `1.64.0` | Provides Playwright, its test runner, assertions, browser contexts, tracing, and command-line tooling. |
| OpenCode Playwright compatibility package | `@playwright/test` pinned to `1.59.1` | Retains the package link and browser revision required by the current OpenCode app E2E and timeline suites. |
| `puppeteer` | npm package pinned to `25.13.0` | Provides Chrome DevTools Protocol and WebDriver BiDi automation for scripts that use the Puppeteer API. |
| `agent-browser` | npm package pinned to `0.39.0` | Provides a command-oriented browser interface for coding-agent workflows. `AGENT_BROWSER_EXECUTABLE_PATH` selects the existing Fedora Chromium binary instead of downloading a browser into the build user's home. |
| Playwright Chrome for Testing | Managed by Playwright `1.64.0` under `/opt/msk/playwright-browsers` | Gives Playwright its tested full-browser revision instead of assuming compatibility with Fedora Chromium. |
| Playwright Chromium headless shell | Managed by Playwright `1.64.0` under `/opt/msk/playwright-browsers` | Supplies the browser revision used by Playwright's default headless Chromium mode. |
| Playwright ffmpeg | Managed by Playwright `1.64.0` under `/opt/msk/playwright-browsers` | Supports Playwright video recording and related media artifacts. |
| OpenCode Playwright Chromium family | Managed by Playwright `1.59.1` under `/opt/msk/playwright-browsers` | Supplies the full Chromium and headless-shell revisions expected by OpenCode's pinned Playwright package. |

The two npm automation packages are installed under
`/opt/msk/browser-tools/node_modules`. A root-level `/node_modules` symlink makes
them resolvable by ordinary CommonJS and ES module imports from projects at any
workspace path, while `/usr/bin/playwright` and `/usr/bin/puppeteer` expose their
CLIs. The exact direct versions are saved in the generated package metadata.
The OpenCode-compatible Playwright package remains under
`/opt/msk/opencode-playwright` so Playwright cache validation retains its pinned
browser revision alongside the general browser-tool revision.

Playwright installs its Chromium family payload but not Playwright Firefox or
WebKit. Puppeteer is configured with `PUPPETEER_EXECUTABLE_PATH` to use Fedora
Chromium and skips its separate Chrome-for-Testing download. Selenium uses
Fedora ChromeDriver and Chromium. agent-browser similarly uses
`AGENT_BROWSER_EXECUTABLE_PATH=/usr/bin/chromium-browser`. These choices provide
all four automation APIs while avoiding additional Puppeteer, Selenium, and
agent-browser downloads.

Installing `nss-tools` does not trust a certificate automatically. Private-CA
tests must import a disposable CA into an isolated profile and must not disable
certificate verification. Browser tests must likewise use disposable writable
profiles and artifact directories rather than modifying the operator's normal
browser state.

## Consequences

- The image remains a broad development environment rather than a minimal
  runtime image.
- Source compilers, headers, and package managers remain in the final image so
  users can build native editor tooling interactively.
- The x86 and ARM images maintain equivalent package and user-facing tool
  surfaces; CI and source-level checks should reject one-sided drift.
- The x86 and ARM images satisfy Neovim 0.12 requirements. PPC64LE does not.
- Chromium, Chromium Headless, browser drivers, and Playwright's browser/media
  payloads materially increase image size and the frequency of security-driven
  rebuilds.
- Several current pip and source selections float. Builds are not fully
  reproducible until those inputs and the PPC64LE Rawhide base are pinned.
- `python-lsp-server[all]` installs a large transitive Python feature set that is
  intentionally not duplicated in this direct-selection inventory.
- agent-browser and the Fedora FFmpeg CLI add further x86 and ARM browser/media
  payload; ast-grep source compilation increases build time on every
  architecture.
- Profilers that inspect processes or kernel counters do not bypass host or
  container security policy. Operators must explicitly grant ptrace access or
  relax `perf_event_paranoid` when a profiling workflow requires it.
- DNF, pip, npm, and LuaRocks continue to resolve transitive dependencies. Their
  resolved package lists should be captured as build artifacts when exact image
  provenance is required.

## Alternatives Considered

### Use Only Distribution Packages

Rejected because the required Neovim, OpenCode, Node.js, LuaJIT PPC64LE support,
and language-server versions are not consistently available from one Fedora
repository across all architectures.

### Remove Build Dependencies from the Final Image

Rejected for the current development-container model because users and editor
package managers need to compile native tools at runtime. A multi-stage minimal
runtime image may be evaluated separately.

### Allow x86_64 and aarch64 to Drift

Rejected because both platforms support the selected Fedora, Node.js, Neovim,
language-server, browser, and agent-tool baselines. Keeping their direct package
and user-facing tool surfaces aligned prevents architecture-dependent MkChad
behavior. PPC64LE exceptions remain documented and validated separately where
upstream availability differs.

### Use Only Lua Language Server for Lua Verification

Rejected because Lua Language Server does not enforce formatting and does not
replace a focused repository-configured linter.

### Use Only the Host Browser

Not selected as the baseline because it leaves URL-opener and browser
availability outside the image. Explicit and verified host-browser integration
remains acceptable for deployments that do not want Chromium in the image.

### Use One Browser Automation API

Rejected for this development image. Playwright, Puppeteer, and Selenium cover
different project ecosystems and test contracts. They share the Fedora browser
where compatibility permits, while Playwright retains its own tested Chromium
revision.

## References

- `nvim/x86/nvim_container_x86.dockerfile`
- `nvim/aarch64/nvim_container_aarch64.dockerfile`
- `nvim/ppc64le/nvim_container_ppc64le.dockerfile`
- `nvim/x86/nvim_container_x86.def`
- `nvim/aarch64/nvim_container_aarch64.def`
- `nvim/ppc64le/nvim_container_ppc64le.def`
- `nvim/bin/mkchad`
- `tests/fedora_base_availability_test.py`
- `tests/fedora_base_availability_unit_test.py`
- [Docker Official Fedora image](https://hub.docker.com/_/fedora)
- [Docker Official Images Fedora manifest](https://github.com/docker-library/official-images/blob/master/library/fedora)
- [StyLua 2.5.2](https://github.com/JohnnyMorganz/StyLua/releases/tag/v2.5.2)
- [Luacheck 1.2.0-1 rockspec](https://luarocks.org/luacheck-1.2.0-1.rockspec)
- [Fedora LuaRocks package](https://packages.fedoraproject.org/pkgs/luarocks/luarocks/)
- [Fedora xdg-utils package](https://packages.fedoraproject.org/pkgs/xdg-utils/xdg-utils/)
- [Fedora Chromium package](https://packages.fedoraproject.org/pkgs/chromium/chromium/)
- [Fedora nss-tools package](https://packages.fedoraproject.org/pkgs/nss/nss-tools/)
- [Fedora Xvfb package](https://packages.fedoraproject.org/pkgs/xorg-x11-server/xorg-x11-server-Xvfb/)
- [Fedora OpenSSH clients package](https://packages.fedoraproject.org/pkgs/openssh/openssh-clients/)
- [Fedora ShellCheck package](https://packages.fedoraproject.org/pkgs/ShellCheck/ShellCheck/)
- [Playwright installation and requirements](https://playwright.dev/docs/intro)
- [Puppeteer supported browsers](https://pptr.dev/supported-browsers)
- [Selenium package](https://pypi.org/project/selenium/4.51.0/)
- [agent-browser package](https://www.npmjs.com/package/agent-browser)
- [ast-grep crate](https://crates.io/crates/ast-grep)
- [jsonschema package](https://pypi.org/project/jsonschema/)
- [Fedora ffmpeg-free package](https://packages.fedoraproject.org/pkgs/ffmpeg/ffmpeg-free/)
