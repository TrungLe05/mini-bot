import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import app.scraper as scraper  # noqa: E402


def test_toc_anchors_and_hr_removed():
    html = ('<ul><li><a href="#A">A</a></li></ul><p>Intro</p><hr>'
            '<p><a name="A"></a></p><h2>Section</h2><p>Text</p>')
    md = scraper.html_to_markdown(html)
    assert "#A" not in md and "---" not in md
    assert "## Section" in md and "Intro" in md


def test_callout_table_becomes_blockquote():
    html = ('<figure class="wysiwyg-table"><table><tbody>'
            '<tr><td><p><strong>NOTE</strong></p></td></tr>'
            '<tr><td>Files stay in Trash.</td></tr></tbody></table></figure>')
    assert "> **Note:** Files stay in Trash." in scraper.html_to_markdown(html)


def test_related_articles_and_footer_removed():
    html = ('<p>Body</p><h2>Related Articles</h2><ul><li><a href="x">Other</a></li></ul>'
            '<h3>That\u2019s all!</h3><p>Marketing text</p>')
    md = scraper.html_to_markdown(html)
    assert "Other" not in md and "Marketing" not in md and "Body" in md


def test_code_block_and_relative_links_kept():
    html = '<p>See <a href="/hc/en-us/articles/1">guide</a>.</p><pre><code>npm start\n</code></pre>'
    md = scraper.html_to_markdown(html)
    assert "[guide](/hc/en-us/articles/1)" in md and "```" in md


def test_literal_html_examples_are_visible_but_code_stays_unchanged():
    md = scraper.html_to_markdown(
        "<p>Set &lt;your tenant&gt; and visit &lt;https://example.com&gt;.</p>"
        "<pre><code>&lt;iframe src=\"demo\"&gt;</code></pre>"
    )
    assert "&lt;your tenant&gt;" in md
    assert "<https://example.com>" in md
    assert "```\n<iframe src=\"demo\">\n```" in md


def test_parse_id_from_url_and_number():
    assert scraper.parse_id("123") == 123
    assert scraper.parse_id("https://x/hc/en-us/articles/456-some-title") == 456
    assert scraper.parse_id("abc") is None
