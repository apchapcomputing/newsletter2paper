"""services.paywall only excludes on a positive marker: a Substack preview whose last block is a
paragraph holding nothing but a link back to the post itself."""
import pytest

from services.paywall import PAYWALLED, detect_paywall

LINK = "https://www.slowboring.com/p/the-post"


def preview(tail):
    return f"<p>The first paragraph of the post&#8230;</p><p>A second one.</p>{tail}"


@pytest.mark.parametrize("tail, link", [
    (f'<p><a href="{LINK}">Read more</a></p>', LINK),
    (f'<p><a href="{LINK}/">Lire la suite</a></p>\n', LINK),                      # localised label, trailing slash/newline
    ('<p><a href="https://example.substack.com/p/x">Read more</a></p>', "http://example.substack.com/p/x"),
    ('<p><a href="https://newsletter.example.org/p/x">Read more</a></p>', "https://newsletter.example.org/p/x"),
])
def test_truncated_paid_preview_is_flagged(tail, link):
    assert detect_paywall(preview(tail), link) == PAYWALLED


SHARE_BUTTON = (f'<p class="button-wrapper" data-component-name="ButtonCreateButton"><a class="button primary" '
                f'href="{LINK}?utm_source=substack&utm_medium=email&utm_content=share&action=share"><span>Share</span></a></p>')


@pytest.mark.parametrize("html", [
    # Real free posts end with a Share button linking to their own page; they must be kept.
    f"<p>Full body of a free post.</p>{SHARE_BUTTON}",
    f'<p>Body</p><p><a href="{LINK}?utm_source=substack">Read more</a></p>',      # a query means it is not the bare tail
    f'<p>Body</p><p><a href="{LINK}#comments">Read more</a></p>',
    f'<p>Body</p><p class="button-wrapper"><a href="{LINK}">Read more</a></p>',   # styled as a button
    f'<p>Body</p><p><a class="button primary" href="{LINK}">Read more</a></p>',
    "<p>I want to bring an older article out from behind the paywall. Subscribe to read more.</p><p>The end.</p>",
    f'<p>Body</p><p><a href="https://other.example.com/p/else">Read more</a></p>',   # points elsewhere
    f'<p>Body</p><p>Want more? <a href="{LINK}">Read more</a></p>',                  # link inside a sentence
    f'<p>Body</p><p><a href="{LINK}">Read more</a> and <a href="{LINK}">again</a></p>',
    f'<p><a href="{LINK}">Read more</a></p><p>Body continues after it</p>',          # not the last block
    f'<p>Body</p><div><a href="{LINK}">Read more</a></div>',                          # not a paragraph
    "<p>Body</p><p><a>Read more</a></p>",                                             # no href
])
def test_free_or_unrecognised_content_is_not_flagged(html):
    assert detect_paywall(html, LINK) is None


@pytest.mark.parametrize("content", [None, "", "   \n"])
def test_no_body_means_no_verdict(content):
    assert detect_paywall(content, LINK) is None


def test_no_item_link_means_no_verdict():
    assert detect_paywall(preview(f'<p><a href="{LINK}">Read more</a></p>'), "") is None


def test_pdf_404_says_when_only_subscriber_only_posts_were_found():
    from routers.pdf import _no_articles_detail

    assert _no_articles_detail({"total_skipped": 3}) == (
        "No full articles found for the specified issue and date range (3 subscriber-only posts skipped)")
    assert "(1 subscriber-only post skipped)" in _no_articles_detail({"total_skipped": 1})
    assert _no_articles_detail({"total_skipped": 0}) == "No articles found for the specified issue and date range"
    assert _no_articles_detail(None) == "No articles found for the specified issue and date range"
