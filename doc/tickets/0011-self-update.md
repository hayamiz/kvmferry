---
title: GUI画面から自動でアップデートできるようにする
type: feature
priority: medium
status: open
created: 2026-12-29
updated: 2026-12-29
---

## Description

新しい版が出たとき、画面のボタンを押すだけで、確認、ダウンロード、入れ替え、再起動までを行う。いまは、`git pull`とビルドをやり直す必要がある。GitHub Releasesでの公開（#0010）が前提になる。

catscopeの`--system-update`を参考にするが、同じ問題を持ち込まない（catscopeの#0056）。

- 入れ替える前に、`SHA256SUMS`との一致と、新しい版が起動することを確かめる
- 版を比べ、同じ版や古い版には入れ替えない
- 通信に時間の上限を付ける
- 途中で失敗したら、元の版に戻す
- 本物のコードをテストする（テストの中で作り直さない）

## Implementation Notes

### 実装したこと

- **About**タブに版の番号と**Check for updates**ボタンを付けた。新しい版があると、ボタンが**Update to … and restart**に変わり、リリースノートを表示する
- 起動すると、裏で新しい版を調べる。あれば、タブの右の空いている場所にリンクで知らせ、押すと**About**タブを開く。操作中の内容、フォーカス、窓の大きさは変えない。通信に失敗しても何も出さない
- `src/kvmferry/update.py`：ダウンロード、`SHA256SUMS`との照合、新しい版の起動の確認、入れ替え、再起動。失敗したら元の版に戻す。途中で**Stop**もできる。設計は`doc/SPEC.md`の「Updates」
- `tests/test_update.py`：手元のHTTPサーバを相手に、成功、同じ版や古い版、壊れたファイル、起動しない版、中止、入れ替えの途中の失敗を確かめる
- `packaging/check_update.py`：本物の配布ファイルで、更新から再起動までを通して確かめる。GitHub Actionsでも各OSで動かす

2026-12-29に、GitHub ActionsのLinux、Windows、macOS（Appleシリコン、Intel）で、本物の配布ファイルを使い、手元のHTTPサーバからの更新と再起動が成功した。本物のGitHub Releasesからの更新は、最初のリリースのあとに確かめる。

### 決めること

1. **リリースの署名**。`SHA256SUMS`で分かるのは破損だけで、GitHubのアカウントが乗っ取られたときは防げない。macOSでは、#0012の証明書で作り手を確かめられる。WindowsとLinuxでも防ぐなら、minisignなどで署名し、公開鍵をアプリに入れる。

### 残りの作業

- macOSの許可が更新しても残るようにする（#0012）
- 最初のリリース（#0010）を公開したあと、次の版への更新を、実機のMacで確かめる
