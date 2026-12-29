---
title: 配列や間隔などの設定を次の起動でも使う
type: enhancement
priority: medium
status: open
created: 2026-12-29
updated: 2026-12-29
---

## Description

Layout、Key interval、After Enter、Enter at the endは、KVM Ferryを終了すると既定値に戻る。US配列のサーバを使う人（既定はJP）や、キー間隔を延ばす必要のあるコンソールでは、起動のたびに設定し直すことになる。

保存するのは設定だけにする。入力した文字列と読み取った結果は、パスワードなどを含みうるので保存しない（`doc/SPEC.md`のPrivacy）。
