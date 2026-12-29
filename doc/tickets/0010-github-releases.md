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

### 決まったこと

- KVM Ferryのライセンスは、MITにする（#0008）
- macOSの署名は、自分で作った証明書を使う（#0012）

### 決めること

1. **Windowsの署名**。なければ、初回にSmartScreenの警告が出る。証明書は有料なので、当面はなしでよいと考える。
2. **配布するOS**。いまの設定は、Linux（x86_64）、Windows（x86_64）、macOS（Appleシリコン、Intel）の4種類。使わないものがあれば外す。
3. **最初のリリースの版の番号と時期**。いまの下書きはv0.1.0。#0012の署名を入れてから出すのがよい。先に出すと、署名を変えた版への更新で、許可のやり直しが1回必要になる。

### 残りの作業

- 証明書での署名（#0012）
- `NEWS.md`のv0.1.0に日付を入れて、`packaging/release.sh`を実行する
- 最初のリリースのあと、`README.md`の先頭に、ダウンロードして使う手順を書く
