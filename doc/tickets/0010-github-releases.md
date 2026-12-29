---
title: GitHub Releasesでのリリース体制を整える
type: feature
priority: high
status: open
created: 2026-12-29
updated: 2026-12-29
---

## Description

いまは、使う人がそれぞれのOSでソースからビルドする必要がある。ビルド済みのアプリをGitHub Releasesで配布できるようにする。自動アップデート（#0011）も、ここで公開したファイルを使う。

catscopeの方法を参考にする。catscopeでは、`NEWS.md`にリリースノートを書き、対話式の`scripts/create-release.sh`が前提の確認、テスト、ビルド、タグ付け、`gh release create`までを行い、`SHA256SUMS`も公開する。

KVM Ferryで変える点は、ビルドの場所である。PyInstallerはほかのOS向けのビルドができないので、手元の1台ではなく、GitHub Actionsの各OSの環境でビルドする。

## Implementation Notes

### 実装したこと

- 版の番号を`src/kvmferry/__init__.py`の`__version__`だけにした
- `NEWS.md`：リリースノート。v0.1.0の下書きを書いた
- `packaging/build.py`：そのOSの配布ファイル（`.zip`、`.dmg`、`.tar.gz`）を作る
- `packaging/release.sh`：前提の確認とテストをして、確認を取ってからタグをpushする
- `.github/workflows/release.yml`：タグをpushすると、Linux（x86_64）、Windows（x86_64）、macOS（Appleシリコン、Intel）でテスト、ビルド、更新の通しの確認を行い、`SHA256SUMS`を付けて**下書き**のリリースを作る。人が下書きを見て公開する
- ライブラリのライセンス文を配布物に入れる（`packaging/third_party.py`）

手順は`DEVELOPMENT.md`の「Releases」。

2026-12-29に、GitHub Actionsの4つの環境で、テスト、ビルド、更新の通しの確認が成功した（`cb53195`）。下書きのリリースを作る部分は、タグをpushしたときにだけ動くので、まだ動かしていない。

### 決めること

1. **KVM Ferryのライセンス**（#0008）。決まるまでリリースできない。
2. **macOSの署名**。いまの署名（ad-hoc）はビルドごとに変わるので、更新のたびに、アクセシビリティと画面収録の許可を`tccutil reset`で消して付け直す必要がある。
   - 自分で作った証明書で署名する：無料。許可は更新しても残る見込み（未確認）。ほかのMacでは、初回に「このまま開く」が要る。証明書と秘密鍵をGitHubのsecretに置く
   - Apple Developer Program（年99ドル）で署名と公証をする：許可が残り、初回の警告も出ない
   - いまのまま：更新のたびに許可をやり直す
3. **Windowsの署名**。なければ、初回にSmartScreenの警告が出る。証明書は有料なので、当面はなしでよいと考える。
4. **配布するOS**。いまの設定は上の4種類。使わないものがあれば外す。
5. **最初のリリースの版の番号と時期**。いまの下書きはv0.1.0。

### 残りの作業

- 決まった署名を`packaging/kvmferry.spec`と`release.yml`に入れる
- 最初のリリースのあと、`README.md`の先頭に、ダウンロードして使う手順を書く
