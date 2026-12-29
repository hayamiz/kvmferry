---
title: Waylandのネイティブの窓に対応する
type: feature
priority: low
status: open
created: 2026-12-29
updated: 2026-12-29
---

## Description

LinuxのWaylandのセッションでは、XWaylandで動く窓しか扱えない。今は、Xorgのセッションを使うか、ブラウザを`--ozone-platform=x11`で起動する必要がある（`README.md`の「Linux with Wayland」）。この回避策自体も、実際のWaylandの環境では確かめていない。

キー送信にはRemoteDesktopポータル、キャプチャにはScreenCastポータルを使う方法が考えられる。どちらもデスクトップ環境ごとに対応が違い、利用のたびに許可の画面が出る。
