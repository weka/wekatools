"""Pin one tool to its release wheel in pyproject.toml's dependencies.

Usage: pin_dependency.py PYPROJECT WHEEL_URL PREVIOUS_VERSION VERSION
Prints GitHub step outputs: changed=true|false and subject=<conventional commit subject>.
"""

import re
import sys


def commit_type(previous: str, version: str) -> str:
    # A tool's release bumps wekatools by the same part, so semver keeps its meaning across both.
    old, new = (tuple(int(part) for part in v.split(".")[:2]) for v in (previous, version))
    if new[0] > old[0]:
        return "feat(deps)!"
    if new[1] > old[1]:
        return "feat(deps)"
    return "fix(deps)"


def main(pyproject: str, wheel_url: str, previous: str, version: str) -> None:
    wheel = wheel_url.rsplit("/", 1)[1]
    dist = wheel.split("-", 1)[0].replace("_", "-")
    line = f'    "{dist} @ {wheel_url}",'
    with open(pyproject) as f:
        text = f.read()

    pinned = re.compile(rf'^    "{re.escape(dist)} @ [^"]*",$', re.MULTILINE)
    if pinned.search(text):
        new_text = pinned.sub(line, text)
        subject = f"{commit_type(previous, version)}: pin {dist} {version}"
    else:
        new_text, count = re.subn(r"^(dependencies = \[\n)", rf"\1{line}\n", text, count=1, flags=re.MULTILINE)
        if count != 1:
            sys.exit("no dependencies = [ block in " + pyproject)
        subject = f"feat(deps): add {dist} {version}"

    if new_text != text:
        with open(pyproject, "w") as f:
            f.write(new_text)
    print(f"changed={'true' if new_text != text else 'false'}")
    print(f"subject={subject}")


if __name__ == "__main__":
    main(*sys.argv[1:])
