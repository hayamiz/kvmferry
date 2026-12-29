---
title: Windowsの実機で動作とビルドを確認する
type: test
priority: high
status: open
created: 2026-12-29
updated: 2026-12-29
---

## Description

Windowsの実機では、まだ一度も動かしていない。wine 9.0では、窓の一覧、フォーカスの移動、US配列の全文字の送信まで動いた。ただしwineはスキャンコードをVKに変換しないため、検証側でその変換を補っていた。

確認の手順は`README.md`の「Checking on a real machine」の1（疑似コンソール）。特に次の点は、wineでも確かめられていない。

- 別アプリの窓（Chrome、Edge）を`PrintWindow`でキャプチャできるか。KVM Ferryで隠れた部分も読めるか
- GUIの表示と最前面表示
- スキャンコードだけの`SendInput`で、ブラウザの`KeyboardEvent.code`が正しくなるか。ローカルがUS配列のとき、JP配列だけにあるキー（`IntlYen`、`IntlRo`）も届くか
- Caps Lockがオンのとき、送信を断るか（ワーカースレッドの`GetKeyState`が最新の状態を返すか）
- PyInstallerでビルドした`dist\kvmferry\kvmferry.exe`が起動し、OCRまで動くか
