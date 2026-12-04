"""Local CommonMark/GFM rendering. Raw HTML and active URLs never reach WebView."""
from functools import lru_cache
from html import escape

def _highlight(code, language, _attrs):
    from pygments import highlight
    from pygments.formatters import HtmlFormatter
    from pygments.lexers import get_lexer_by_name
    from pygments.util import ClassNotFound
    try: lexer=get_lexer_by_name(language or 'text')
    except ClassNotFound: return ''
    return highlight(code,lexer,HtmlFormatter(nowrap=True))

@lru_cache(maxsize=256)
def render(text):
    import bleach
    from markdown_it import MarkdownIt
    from mdit_py_plugins.footnote import footnote_plugin
    from mdit_py_plugins.tasklists import tasklists_plugin
    from mdit_py_plugins.deflist import deflist_plugin
    parser=MarkdownIt('commonmark',{'html':False,'linkify':True,'highlight':_highlight})
    parser.enable(['table','strikethrough','linkify'])
    parser.use(footnote_plugin).use(tasklists_plugin).use(deflist_plugin)
    tags={'p','br','hr','h1','h2','h3','h4','h5','h6','strong','em','s','del','blockquote','ul','ol','li','pre','code','a','img','table','thead','tbody','tr','th','td','sup','span','section','input','dl','dt','dd'}
    attrs={'a':['href','title','class','id'],'img':['src','alt','title'],'code':['class'],'span':['class'],'ol':['start'],'li':['class','id'],'ul':['class'],'section':['class'],'sup':['class'],'input':['type','checked','disabled'],'th':['align'],'td':['align']}
    return bleach.clean(parser.render(str(text)),tags=tags,attributes=attrs,protocols={'https','http','mailto'},strip=True)

def export_html(text):
    return '<!doctype html><html lang="ru"><meta charset="utf-8"><title>JARVIS Markdown</title><style>body{max-width:900px;margin:50px auto;padding:24px;font:17px/1.7 Segoe UI,sans-serif;color:#202936}pre{overflow:auto;background:#edf1f6;padding:18px;border-radius:10px}code{font-family:Consolas,monospace}table{border-collapse:collapse;width:100%}td,th{border:1px solid #bec9d7;padding:8px}blockquote{border-left:3px solid #69a6bf;padding-left:18px}img{max-width:100%}</style>'+render(text)+'</html>'
