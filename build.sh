#!/usr/bin/env bash
set -euo pipefail

cd -- "$(dirname -- "$0")"
python_bin="${PYTHON:-python3}"
target="$("$python_bin" -c 'from xiangqi_pyqt.resource_path import get_platform_target; print(get_platform_target())')"
"$python_bin" -m PyInstaller xiangqi.spec

output="dist/xiangqi-pyqt-$target"
if [[ "$target" == windows-* ]]; then
    output+=".exe"
fi
if [[ ! -s "$output" ]]; then
    printf '未生成预期的可执行文件 %s\n' "$output" >&2
    exit 1
fi
printf '打包完成 %s\n' "$output"
