---
title: macOSの実機で動作とビルドを確認する
type: test
priority: high
status: open
created: 2026-12-29
updated: 2026-12-29
---

## Description

macOSでは、まだ一度も動かしていない。使うAPIの名前がpyobjcにあることを、配布物の中身で確かめただけである。

確認の手順は`README.md`の「Checking on a real machine」の1（疑似コンソール）。特に次の点を見る。

- アクセシビリティと画面収録の許可を求める表示が出て、許可して再起動すると使えるか
- `screencapture -l`で、kvmferryに隠れた窓もキャプチャできるか
- 同じアプリに複数の窓があるとき、選んだ窓にフォーカスが移るか（窓は題名で照合している）
- US／JP配列とも、記号を含む全文字が届くか
- `packaging/build-macos.sh`でビルドした`.dmg`からインストールしたアプリが起動し、OCRまで動くか（手順は`README.md`の「macOS installer」）
- 他のアプリが全画面表示のとき、kvmferryが見えるか

### 経過

- 2026-12-29: 実機のFirefoxで、Sendを押しても文字が届かなかった。アクセシビリティを、kvmferryを起動したiTermでなくFirefoxに許可していたことが原因で、iTermに許可すると届くようになった。kvmferryの案内が許可の対象のアプリを示さず、許可のない送信も失敗として扱っていなかったので、両方を直した。上の項目のうち、確認できたのはキー送信が動くことだけで、ほかはこれから。
