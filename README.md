# tiko-packages

The package index of the [tiko](https://github.com/PaulSquires/tiko-lang) language: one TOML
file per package, `packages/<owner>/<name>.toml`, listing its versions. The compiler reads it
from **https://packages.tiko-lang.net/**, built from this repository by GitHub Pages. When that host
cannot be reached, it reads `https://raw.githubusercontent.com/PaulSquires/tiko-packages/main/`
instead.

The index holds no code. Each version names a source archive, usually a GitHub tag's
`.tar.gz`, and the archive's tree hash. `tiko` fetches the archive, checks the hash, and
records both in `tiko.lock`.

## Using a package

```
tiko add paulsquires/csv          # the newest version, written to tiko.toml as csv = { pkg = ..., version = ... }
tiko search csv                   # name, description and keywords
tiko update                       # newer compatible versions, rewriting tiko.lock
```

Browse the packages at https://packages.tiko-lang.net/.

## Publishing a package

1. Make it a package: `tiko new --lib <name>` writes a `tiko.toml` with every field the index
   needs: `name`, `version`, `description`, `license`, `repository`, `tiko` (the oldest compiler
   it builds with), and optionally `keywords`.
2. Put it on GitHub, then tag the version and push the tag (`git tag v1.0.0 && git push --tags`).
3. From the package's directory, run:

   ```
   tiko publish --check --open-pr
   ```

   It checks everything the index's CI will check:
   - the manifest's fields;
   - that the tag's archive is your working tree;
   - that every dependency is an index package and resolves;
   - that the version is above every published one;
   - that each public module compiles as a dependency.

   It then forks this repository, writes the entry and opens the pull request, using `gh`,
   signed in as you.

   Without `--open-pr`, it prints the entry for you to add by hand. `--write <checkout>` writes
   it into a clone.

The PR runs **validate** on Windows and Linux. That check builds the compiler and runs
`tiko publish --verify`, which re-fetches and re-checks every new version.

**What happens next:**

| The PR | Then |
| --- | --- |
| a new version of a package that is in the index, by its owner or a maintainer | merges itself once validate passes |
| a new package, or a new owner | waits for the maintainer's review, then merges |
| anything else | waits for review |

## Prebuilt natives

A package that wraps a C library can ship it built, one archive per target. `tiko new --lib
<name> --natives` sets this up: `csrc/` for the C sources, and a workflow that builds them for
windows-x86_64, linux-x86_64 and macos-arm64 when a `v*` tag is pushed, and attaches
`<name>-<version>-<target>.tar.gz` to the tag's release. An archive holds only `lib/`.

`tiko.toml` names the targets and the licences of what the archives contain:

```toml
natives = ["windows-x86_64", "linux-x86_64", "macos-arm64"]
native-licenses = ["MIT"]
```

`tiko publish --check` fetches each archive, hashes it, links against this machine's, and
writes every target's URL and hash into the entry. A build fetches only its own target's
archive and checks that hash. CI links each runner's own target again.

## The mirror

The **publish** workflow keeps a copy of every published version's source archive and native
archives as a release of this repository, tagged `<owner>.<name>-<version>`. When a package's
own download is gone or changed, tiko fetches from that copy instead (`mirror` in
`config.toml`). The hash in the entry still decides what is accepted, so the mirror cannot
change what a build gets.

## Yanking

A broken version is yanked, never deleted. From the package's directory:

```
tiko publish --yank 1.0.0 --open-pr
```

The PR only adds `yanked = true` to that version, and merges itself like a new version.
`--unyank` takes it back. A yanked version is skipped when tiko picks a version, and a
project whose `tiko.lock` already names it still builds, with a warning.

## Owners

`owners/<login>.toml` says who may publish under `packages/<login>/`:

```toml
kind = "user"
login = "yourlogin"
github-id = 12345678          # gh api user --jq .id
maintainers = []              # other accounts' numeric ids that may publish here too
```

`tiko publish` writes the file with your first package. The numeric id, not the login, is what
is checked: an account that is renamed keeps its id, and a login that changes hands does not
bring the right to publish.

## Rules

- **Names.**
  - A package name is `[a-z][a-z0-9_]*`.
  - An owner is a GitHub login, lower-cased.
  - `std`, `sys`, `vendor`, `fbx`, `tiko*` and `main` are reserved.
- **A published version never changes.** Only `yanked = true` may be added to it. A yanked
  version stays fetchable for the locks that name it, but no new resolution picks it.
- **Each new version is above every published one.**
- **Dependencies are index packages.** No `path`, `url` or `git` dependencies; `[dev-dependencies]`
  are exempt.
- **No code runs at install.** A package is source, and nothing executes when it is added or built.
