import sys
from pathlib import Path
import unittest
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from markdown_view import render,export_html

class MarkdownTests(unittest.TestCase):
    def test_commonmark_and_extensions(self):
        text='# Title\n\n**bold** and *italic* and ~~gone~~\n\n> quote\n\n- [x] done\n- [ ] next\n\n| A | B |\n| --- | --- |\n| 1 | 2 |\n\nA note[^1].\n\n[^1]: footnote\n\nhttps://example.com\n'
        html=render(text)
        for token in ('<h1>Title</h1>','<strong>bold</strong>','<em>italic</em>','<s>gone</s>','<blockquote>','<table>','type="checkbox"','footnote','href="https://example.com"'):
            self.assertIn(token,html)
    def test_code_and_images(self):
        html=render('```python\nprint("ok")\n```\n\n![description](https://example.com/a.png)')
        self.assertIn('<pre>',html);self.assertIn('print',html);self.assertIn('alt="description"',html)
    def test_active_html_and_links_cannot_execute(self):
        html=render('<script>alert(1)</script>\n\n<img src=x onerror=alert(1)>\n\n[bad](javascript:alert(1))')
        self.assertNotIn('<script',html);self.assertNotIn('<img src=x',html);self.assertNotIn('href="javascript:',html)
    def test_export_is_standalone(self):
        html=export_html('## Hello\n\n**world**')
        self.assertIn('<!doctype html>',html);self.assertIn('<h2>Hello</h2>',html);self.assertIn('<strong>world</strong>',html)

if __name__=='__main__':unittest.main()
