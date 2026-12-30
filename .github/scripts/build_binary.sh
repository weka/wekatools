#!/usr/bin/env bash
# Builds dist/wekatools-linux-<arch> (arch x86_64, the default, or aarch64): a single executable
# that carries its own Python, so hosts need none. Resolving inside manylinux2014 (glibc 2.17)
# picks only wheels that run on CentOS 7 and up; pex's --platform can't, as it can't evaluate
# python_full_version markers. Building for the other architecture needs QEMU binfmt.
set -euo pipefail
arch="${1:-x86_64}"
case "$arch" in
    x86_64) docker_platform=linux/amd64 ;;
    aarch64) docker_platform=linux/arm64 ;;
    *) echo "usage: $0 [x86_64|aarch64]" >&2; exit 2 ;;
esac
docker run --rm --platform "$docker_platform" --user "$(id -u):$(id -g)" \
    -e HOME=/tmp -e SETUPTOOLS_SCM_PRETEND_VERSION \
    -v "$PWD:/src" -w /src "quay.io/pypa/manylinux2014_$arch" sh -ec "
        git config --global --add safe.directory /src
        py=/opt/python/cp315-cp315/bin/python
        \$py -m pip install -q --user pex==2.109.5
        \$py -m pex . \\
            --scie eager --scie-only --scie-pbs-stripped \\
            --scie-python-version 3.15 \\
            --scie-platform linux-$arch \\
            -c wekatools \\
            --scie-name-style platform-file-suffix \\
            -o dist/wekatools"
