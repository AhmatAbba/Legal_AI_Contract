from legalguard.ui_style import card, section


def test_card_escapes_dynamic_values():
    html = card('<script>', '<img>', '&', 'invalid;color:red')
    assert '<script>' not in html and '<img>' not in html
    assert '&lt;script&gt;' in html and '&lt;img&gt;' in html
    assert '&amp;' in html
    assert 'invalid;color:red' not in html


def test_section_escapes_title():
    assert '&lt;title&gt;' in section('01', '<title>')
