from pathlib import Path

SITE_ROOT = Path(__file__).parents[1] / "site"


def test_bilingual_product_pages_present_consistent_sales_terms() -> None:
    japanese = (SITE_ROOT / "ja" / "index.html").read_text(encoding="utf-8")
    english = (SITE_ROOT / "en" / "index.html").read_text(encoding="utf-8")

    for page in (japanese, english):
        assert "15 USD" in page
        assert "14" in page
        assert "GitHub" in page
        assert "Linux" in page
        assert "tama_develop" in page


def test_vercel_config_serves_static_site_without_secret_values() -> None:
    config = (SITE_ROOT / "vercel.json").read_text(encoding="utf-8")

    assert '"cleanUrls": true' in config
    assert "api_key" not in config.lower()
    assert "secret" not in config.lower()
