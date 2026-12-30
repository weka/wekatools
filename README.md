# wekatools

One CLI for the WEKA field tools. Each tool is its own Python library and release; wekatools pins
them and exposes each as a subcommand.

| Subcommand | Tool |
|---|---|
| `bios` | [bios_tool](https://github.com/weka/bios_tool) |
| `checker` | [wekachecker](https://github.com/weka/wekachecker) |
| `config` | [wekaconfig](https://github.com/weka/wekaconfig) |
| `tester` | [wekatester](https://github.com/weka/wekatester) |
| `upgrade-checker` | [weka_upgrade_checker](https://github.com/weka/weka_upgrade_checker) |

`wekatools --version` lists the version of every tool it carries.

## Install and run

A single Linux executable, for x86_64 or aarch64, with its own Python (no Python needed on the
host; glibc 2.17+, so CentOS 7 and later):

```bash
curl -Lo wekatools https://github.com/weka/wekatools/releases/latest/download/wekatools-linux-$(uname -m)
chmod +x wekatools
./wekatools --help
./wekatools upgrade-checker --help
```

On first run it unpacks its Python into `~/.cache/nce` (set `SCIE_BASE` to use another directory).

`wekatools self-update` replaces it with the latest release, after checking the download against
the release's sha256 digest (`--check` only reports whether one is out). Installed with pip, it
pip-installs the latest release's wheel instead.

As a Python package (3.15+), from a [release](https://github.com/weka/wekatools/releases):

```bash
pip install https://github.com/weka/wekatools/releases/download/v<version>/wekatools-<version>-py3-none-any.whl
```

## Adding a tool

A tool library declares its `main(argv)` in the `wekatools.commands` entry-point group:

```toml
[project.entry-points."wekatools.commands"]
my-tool = "my_tool:main"
```

and its release workflow sends `lib-released` to this repo (see weka_upgrade_checker's
`release.yaml`). `.github/workflows/bump.yaml` then opens a PR that pins the new release and merges
itself once checks pass; that merge releases wekatools. Adding a tool is `feat(deps)`, a tool's
minor release `feat(deps)`, its patch `fix(deps)`, its major `feat(deps)!`.

The bump needs the `WEKATOOLS_APP_ID` variable and `WEKATOOLS_APP_PRIVATE_KEY` secret: a GitHub App
installed on this repo and the tool repos, with Contents and Pull requests write. Tool repos need
the same two (Contents write on this repo is enough there) to send the event.

## Development

```bash
pip install -e '.[test]' pre-commit
pre-commit install   # lint on commit, Conventional Commit messages
pytest
.github/scripts/build_binary.sh aarch64   # or x86_64 (the default); writes dist/wekatools-linux-<arch>
```

Merging to `main` releases automatically: `fix:`/`perf:` bump the patch version, `feat:` the minor,
a `!` or `BREAKING CHANGE:` the major; `docs:`, `test:`, `ci:`, `chore:` and the other types don't
release. Only rebase-merge is allowed.
