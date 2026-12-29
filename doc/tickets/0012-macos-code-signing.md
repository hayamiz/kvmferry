---
title: macOS版を自分で作った証明書で署名し、更新しても許可が残るようにする
type: feature
priority: high
status: open
created: 2026-12-29
updated: 2026-12-29
---

## Description

macOSは、アクセシビリティと画面収録の許可を、アプリの「designated requirement」（同じアプリだと見分ける条件）に結び付けて覚える。いまの署名（ad-hoc）では、この条件がビルドごとに変わる。そのため、更新するたびに`tccutil reset`で古い許可を消し、許可し直す必要がある。

自分で作った（自己署名の）証明書で毎回署名し、条件を固定する。自動アップデート（#0011）を実用にするために必要である。Apple Developer Program（年99ドル）は使わない。

## Implementation Notes

### 調べて分かったこと

- Appleの技術者は、許可が更新で消える理由を「ad-hocの署名には安定したdesignated requirementがなく、新しい版が前の版と同じコードだと判断できない」と説明し、変わらない証明書での署名を勧めている（勧めているのはAppleが発行した証明書）。[フォーラム795739](https://developer.apple.com/forums/thread/795739)
- 自己署名の証明書は、2つの版が同じ作り手のものだと確かめる用途には使える。ただし、作り手が誰かは証明できず、Appleは「自己署名の証明書で署名したアプリを配布しないこと」と書いている。[Code Signing Guide](https://developer.apple.com/library/archive/documentation/Security/Conceptual/CodeSigningGuide/Procedures/Procedures.html)
- PyInstallerの`codesign_identity`には、自己署名の証明書を使えない。指定するとhardened runtimeが有効になり、同梱のライブラリの読み込みが拒否される。[PyInstallerの文書](https://pyinstaller.org/en/stable/feature-notes.html)

ここから考えた方法は、**PyInstallerにはいままでどおりad-hocで署名させ、できた`.app`の外側だけを、hardened runtimeなしで署名し直す**ことである。この方法そのものを説明した資料は見つかっていないので、下の「確かめること」で確認する。

この署名では、ほかのMacで初めて開くときの警告は消えない（「このまま開く」が要る）。

### 証明書の作り方

1回だけ行う。以後のすべての版で、同じ証明書を使う。

**方法A：コマンド**（おすすめ。そのままGitHubに登録できる形になる）。リポジトリの外の、自分だけが読める場所で実行する。

```bash
cat > cert.cnf <<'END'
[req]
distinguished_name = subject
x509_extensions = extensions
prompt = no
[subject]
CN = KVM Ferry Code Signing
[extensions]
basicConstraints = critical, CA:false
keyUsage = critical, digitalSignature
extendedKeyUsage = critical, codeSigning
END
openssl req -x509 -newkey rsa:2048 -sha256 -nodes -days 7300 \
    -config cert.cnf -keyout key.pem -out cert.pem
openssl pkcs12 -export -legacy -inkey key.pem -in cert.pem \
    -name "KVM Ferry Code Signing" -out cert.p12    # パスワードを決めて入力する
openssl x509 -in cert.pem -noout -fingerprint -sha1  # 署名の条件に使う値
```

`-legacy`は、OpenSSL 3で作った`.p12`をmacOSの`security import`が読めないことがあるため。macOS標準のLibreSSLの`openssl`にこのオプションがなければ、外す。LinuxのOpenSSL 3.0.13で、用途が「Code Signing」の証明書ができることは確かめた。

**方法B：キーチェーンアクセス**。「証明書アシスタント」の「証明書を作成」で、固有名のタイプを「自己署名ルート」、証明書のタイプを「コード署名」にする。「デフォルトを無効化」を選んで有効期間を延ばす。できたら`.p12`で書き出す。

**保管**：`cert.p12`とパスワードをパスワードマネージャに入れ、`key.pem`は消す。なくすと、次の版で許可のやり直しが必要になる。漏れると、KVM Ferryの許可を引き継ぐ別のアプリを作られるおそれがある。リポジトリには入れない。

### 実装

1. GitHubのsecretに、`MACOS_CERTIFICATE`（`base64 < cert.p12`の出力）と`MACOS_CERTIFICATE_PASSWORD`を登録する（人の作業）。
2. `release.yml`のmacOSのジョブで、一時的なキーチェーンを作って証明書を入れる：`security create-keychain`、`unlock-keychain`、`import cert.p12 -T /usr/bin/codesign`、`set-key-partition-list -S apple-tool:,apple:,codesign:`、`list-keychains`。最後に消す。
3. `packaging/build-macos.sh`で、`.dmg`を作る前に外側だけを署名する。証明書がなければ、いままでどおりad-hocのままにして、その旨を表示する。手元のMacでも同じ証明書を使えば、手元のビルドでも許可が残る。

   ```bash
   codesign --force --sign "${sha1}" \
       -r="designated => identifier \"io.github.hayamiz.kvmferry\" and certificate leaf = H\"${sha1}\"" \
       "dist/KVM Ferry.app"
   ```

4. タグをpushしたときに証明書がなければ、リリースを止める。
5. `src/kvmferry/update.py`で、入れ替える前に、新しい版がいまの版の条件を満たすことを`codesign --verify -R`で確かめる。許可が残ることと、作り手が同じことを、まとめて保証できる。
6. `README.md`の「macOS installer」の、許可のやり直しの説明を直す。

### 確かめること

- 署名し直したアプリが起動し、同梱のライブラリを読み込めるか（GitHub Actionsの`packaging/check_update.py`で分かる）
- 2回ビルドして、`codesign -d -r- "KVM Ferry.app"`の結果が同じになるか
- 信頼していない証明書でも、GitHub Actionsの環境で`codesign`が使えるか。「unable to build chain to self-signed root」と出て失敗したら、`security add-trusted-cert`で信頼させる
- **実機のMacで、更新したあとも2つの許可が残るか**。これが目的なので、最初のリリースの前に、版の番号だけを変えた2つのビルドで試す

### 人の作業

- 証明書を作って保管し、GitHubのsecretを2つ登録する
- 実機のMacで、許可が残ることを確かめる
