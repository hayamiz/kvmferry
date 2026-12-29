---
title: Ctrl+CやF2などの特殊キーを送れるようにする
type: feature
priority: low
status: open
created: 2026-12-29
updated: 2026-12-29
---

## Description

送れるのはASCIIの文字とTab、Enterだけで、Esc、矢印、Fキー、Ctrlとの組み合わせ、Ctrl+Alt+Delは送れない。今は、コンソール側の仮想キーボードを使う必要がある。

Ctrl+Alt+DelやWinキーを含む組み合わせは、ローカルのOSが先に受け取ることがあり、送れない可能性がある。対象のキーを決める前に確かめる。
