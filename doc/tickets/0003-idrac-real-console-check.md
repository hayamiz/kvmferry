---
title: 実際のiDRACの仮想コンソールで送信とOCRを確認する
type: test
priority: high
status: open
created: 2026-12-29
updated: 2026-12-29
---

## Description

検証に使ったのはChromeで開いた疑似コンソールで、実際のiDRACの画面では確かめていない。

確認の手順は`README.md`の「Checking on a real machine」の2。サーバのシェルで`cat > /dev/null`を実行してから、送信を試す。次のことを記録する。

- iDRACの世代と、記号が正しく届いたLayoutの設定（**Test layout**で調べる。コンソールがキーの位置を送るのか、文字を変換して送るのかが分かる）
- 文字が抜けないキー間隔（既定は30 ms）と、Enter後の待ち時間（既定は200 ms）。約1000文字の長文で確かめる
- 文字の多い画面でのOCRの精度。合成画像では約97%だった

既定値が合わなければ、この結果をもとに変える。
