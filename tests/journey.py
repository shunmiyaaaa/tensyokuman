"""Opt-in E2E. Run against a disposable local instance with a populated catalog."""

import os
import secrets

from playwright.sync_api import sync_playwright


def run(browser):
    page = browser.new_page(
        locale="ja-JP", timezone_id="Asia/Tokyo", viewport={"width": 390, "height": 844}
    )
    page.set_default_timeout(7000)
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.on("dialog", lambda d: (errors.append(d.message), d.dismiss()))
    page.on(
        "response",
        lambda r: print("HTTP", r.status, r.url) if r.status >= 400 else None,
    )

    def click(name):
        page.get_by_role("button", name=name, exact=True).first.click()

    def snap(name):
        page.wait_for_timeout(400)
        assert not errors, errors
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth"), name
        page.screenshot(path=f"docs/screens/{name}.png")

    page.goto("http://127.0.0.1:3131")
    click("新規アカウントを作成")
    page.get_by_label("メールアドレス").fill("career+" + secrets.token_hex(2) + "@example.com")
    page.get_by_label("パスワード").fill(secrets.token_urlsafe(24))
    click("新規登録")
    click("登録する")
    page.get_by_label("履歴書・職務経歴書", exact=True).set_input_files(
        dict(
            name="career.txt",
            mimeType="text/plain",
            buffer="バックエンドエンジニアとして6年。Python、AWS、Go、Terraform、Docker、Kubernetes、Linux、GCP、SQLを使ったシステム開発。".encode(),
        )
    )
    click("経歴を読み取る")
    page.get_by_text("経歴を反映しました", exact=False).first.wait_for()
    page.get_by_label("希望条件を文章で入力").fill(
        "勤務地は東京を希望。Pythonを使いたい。インターンは除外。"
    )
    click("文章から条件を反映")
    page.get_by_label("優先度").first.wait_for()
    click("プロフィールを保存")
    page.get_by_text("今日のおすすめ", exact=False).first.wait_for()
    page.locator("article").first.wait_for()
    page.wait_for_timeout(3100)
    snap("mobile")
    print(page.locator("article").first.inner_text())
    page.set_viewport_size({"width": 1440, "height": 1000})
    snap("home")
    page.set_viewport_size({"width": 320, "height": 568})
    click("詳細を見る")
    assert (
        page.get_by_text("公式応募ページ")
        .first.get_attribute("href")
        .startswith("https://jobs.lever.co/")
    )
    snap("detail")
    click("応募準備を始める")
    for field in ["志望動機", "自己PR"]:
        click(field)
        click(field + "を生成")
        page.get_by_text("ローカル処理で生成", exact=False).wait_for()
        assert page.get_by_role("textbox", name=field).input_value()
    click("すべて保存")
    page.get_by_text("書類を保存しました").wait_for()
    page.set_viewport_size({"width": 390, "height": 844})
    snap("prepare")
    click("選考管理")
    page.get_by_label("メモ・提出予定ファイル").fill("求人票の開発体制を確認する")
    click("選考状況を保存")
    page.get_by_text("選考状況を保存しました").wait_for()
    click("閉じる")
    page.reload()
    click("応募管理")
    assert page.get_by_label("選考状況", exact=True).first.input_value() == "応募準備中"
    click("カンバン")
    snap("tracker")
    assert not errors, errors
    print("journey OK")


if __name__ == "__main__":
    with sync_playwright() as pw:
        b = pw.chromium.launch(executable_path=os.getenv("CHROMIUM", "/usr/bin/chromium"))
        run(b)
        b.close()
