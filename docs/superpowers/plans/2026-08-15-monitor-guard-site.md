# MonitorGuard紹介サイト Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Lemon Squeezyの登録・審査に使える日英2言語のMonitorGuard紹介サイトをVercelへ公開する。

**Architecture:** 依存関係のない静的サイトを`site/`に置く。HTMLの言語別ページと共通CSSを使い、Vercel設定はこのディレクトリを公開するだけにする。

**Tech Stack:** HTML, CSS, JavaScript, Vercel CLI

**Spec:** `docs/superpowers/specs/2026-08-15-monitor-guard-site-design.md`

## Global Constraints

- 日本語と英語で製品範囲・料金・返金期間・サポート先を一致させる。
- 月額15 USD、Linux対応、購入後14日以内の全額返金を明記する。
- 未公開機能や決済・ライセンス連携を提供済みと記載しない。
- 個人情報・APIキー・Lemon Squeezyの秘密値をサイトへ含めない。

### Task 1: 静的サイトと多言語コンテンツ

**Files:**
- Create: `site/index.html`
- Create: `site/ja/index.html`
- Create: `site/en/index.html`
- Create: `site/assets/site.css`
- Create: `site/assets/site.js`

- [ ] **Step 1: 言語ページの必須文言を検査するテストを書く。**
- [ ] **Step 2: テストがサイト不在で失敗することを確認する。**
- [ ] **Step 3: 日英ページ、言語切替、製品・価格・返金・サポート・法務情報を実装する。**
- [ ] **Step 4: 文言検査を再実行して通す。**

### Task 2: Vercel用設定と公開

**Files:**
- Create: `site/vercel.json`
- Modify: `README.md`

- [ ] **Step 1: 主要URLと静的設定を検査するテストを書く。**
- [ ] **Step 2: 検査が設定不在で失敗することを確認する。**
- [ ] **Step 3: Vercel設定とサイト公開先をREADMEへ記載する。**
- [ ] **Step 4: テスト、静的検査、Vercel本番デプロイを実行する。**
