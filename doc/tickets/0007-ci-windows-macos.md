---
title: GitHub Actionsでテストとビルドを各OSで行う
type: test
priority: medium
status: open
created: 2026-12-29
updated: 2026-12-29
---

## Description

WindowsとmacOSのバックエンドには自動テストがなく、変更のたびに実機での確認が要る。リポジトリをGitHubに置いたので、GitHub ActionsのWindowsとmacOSの環境を使える。

- 3つのOSで、単体テストとPyInstallerのビルドを行う
- Linuxでは、`tests/test_e2e_x11.py`も動かす
- Windowsでは、疑似コンソールを相手にした送信とキャプチャの自動テストを検討する。macOSは、アクセシビリティと画面収録の許可が必要なので、できる範囲を調べる

ビルドしたものを配布するかどうかは、ライセンスを決めてから考える。

2026-12-29追記：リリース用の`.github/workflows/release.yml`（#0010）で、3つのOSの単体テストとビルド、Linuxの`tests/test_e2e_x11.py`を動かすようにした。ただし、動くのはビルドに関わるファイルを変えたときと、リリースのときだけである。このチケットには、変更のたびに動かすことと、Windowsでの送信とキャプチャの自動テストが残る。
