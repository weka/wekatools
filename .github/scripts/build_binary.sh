#!/usr/bin/env bash
# Builds dist/wekatools-linux-x86_64: a single executable that carries its own Python, so
# hosts need none. Resolving inside manylinux2014 (glibc 2.17) picks only wheels that run on
# CentOS 7 and up; pex's --platform can't, as it can't evaluate python_full_version markers.
set -euo pipefail
docker run --rm --platform linux/amd64 --user "$(id -u):$(id -g)" \
    -e HOME=/tmp -e SETUPTOOLS_SCM_PRETEND_VERSION \
    -v "$PWD:/src" -w /src quay.io/pypa/manylinux2014_x86_64 sh -ec '
        git config --global --add safe.directory /src
        py=/opt/python/cp315-cp315/bin/python
        $py -m pip install -q --user pex==2.109.5
        $py -m pex . \
            --scie eager --scie-only --scie-pbs-stripped \
            --scie-python-version 3.15 \
            --scie-platform linux-x86_64 \
            -c wekatools \
            --scie-name-style platform-file-suffix \
            -o dist/wekatools'
