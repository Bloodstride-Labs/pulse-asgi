#!/bin/sh
set -eu
dir="${1:-.work/blood}"
mkdir -p "$dir"
file=blood-0.0.25-linux-x86_64.tar.gz
curl -fLsS --retry 3 "https://github.com/anomalyco/blood/releases/download/v0.0.25/$file" -o "$dir/$file"
(cd "$dir" && echo "0c5e90877eda2a174500dbe02f37b35b0c5e771a7e60919b3eb42cb517fd7e84  $file" | sha256sum -c - && tar -xzf "$file")
"$dir/blood" --version
