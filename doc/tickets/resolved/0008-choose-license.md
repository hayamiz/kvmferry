---
title: ライセンスを決める
type: chore
priority: medium
status: resolved
created: 2026-12-29
updated: 2026-12-29
---

## Description

リポジトリにライセンスがない。公開する場合や、ビルドしたものを配布する場合は、先に決める必要がある。隣のcatscopeはMITである。

配布物には、PySide6（LGPL-3.0など）、python-xlib（LGPL-2.1以降）、RapidOCR（Apache-2.0）、ONNX Runtime（MIT）、OpenCV（Apache-2.0）が入る。配布するときは、これらの表示も必要になる。

決めたら、`LICENSE`を置き、`pyproject.toml`の`license`と`README.md`に書く。

2026-12-29追記：配布物に入るライブラリのライセンス文は、ビルドのときに集めて`licenses/`に入れるようにした（`packaging/third_party.py`）。残るのは、KVM Ferry自身のライセンスを決めて`LICENSE`を置くことである。`LICENSE`がない間は、`packaging/release.sh`とGitHub Actionsがリリースを止める。

## Resolution

2026-12-29に、MITに決まった。`LICENSE`を置き、`pyproject.toml`と`README.md`に書いた。配布物の`licenses/`にも入る。
