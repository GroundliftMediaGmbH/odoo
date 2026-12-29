"""Apply public copy to Groundlift-owned app pages, never Odoo checkout,
the POS kitchen display, or externally embedded provider documents."""
import re
from lxml import html, etree
from odoo.http import request
from ..models.app_text import REQUIRED_CONTEXT

def overrides():
    if not hasattr(request,'_gl_app_copy_cache'):
        rows=request.env['gl.app.text'].sudo()._overrides()
        # The general layout respects every visibility switch. Actual consent,
        # revocation and paid/collected status are independent safety contexts.
        # No suppressed disclosure may leave an enabled consent submission.
        request._gl_app_copy_cache=contextual_rows(rows)
    return request._gl_app_copy_cache

def contextual_rows(rows):
    return {key:({'text':key,'visible':True} if row.get('fixed') or
        (key in REQUIRED_CONTEXT and not row.get('visible',True)) else row)
        for key,row in rows.items()}

def resolve(source,rows,params=None):
    row=rows.get(source,{})
    value=row.get('text') or source
    if params:
        value=re.sub(r'\{([a-zA-Z_][a-zA-Z0-9_]*)\}',lambda m:str(params.get(m.group(1),m.group(0))),value)
    return value,bool(row.get('visible',True))

def copy_text(source,**params):
    value,visible=resolve(source,overrides(),params)
    return value if visible else ''

def match_copy(source,rows):
    if source in rows:return resolve(source,rows)
    # Template keys are limited to known presentation strings; values such as
    # actual prices, quantities and bar names remain untouched.
    for pattern in rows:
        names=re.findall(r'\{([a-zA-Z_][a-zA-Z0-9_]*)\}',pattern)
        if not names or len(set(names))!=len(names):continue
        parts=re.split(r'\{[a-zA-Z_][a-zA-Z0-9_]*\}',pattern)
        regexp=''.join(re.escape(part)+(r'(.+?)' if i<len(names) else '') for i,part in enumerate(parts))
        m=re.fullmatch(regexp,source)
        if m:return resolve(pattern,rows,dict(zip(names,m.groups())))
    return None

def localized_markup(markup,rows):
    """Text-only substitutions. Never change href/action/value/IDs/CSRF
    or inject markup. Hiding an action removes the corresponding form."""
    if not rows or not isinstance(markup,(str,bytes)):return markup
    try:doc=html.document_fromstring(markup.decode('utf-8') if isinstance(markup,bytes) else markup)
    except (ValueError,TypeError,UnicodeError,etree.ParserError):return markup
    # Buttons/links: handle before individual text nodes.
    for node in list(doc.xpath('//button|//a')):
        source=''.join(node.itertext()).strip()
        result=match_copy(source,rows)
        if result is None:continue
        value,visible=result
        if not visible:
            if node.tag=='button':
                forms=node.xpath('ancestor::form[1]')
                target=forms[0] if forms else node
            else:target=node
            if target.getparent() is not None:target.drop_tree()
        elif value!=source:
            # Preserve descendants (icons/markup) when present. Current
            # Groundlift action labels are plain text.
            if len(node)==0:node.text=value
    for node in list(doc.iter()):
        if not isinstance(node.tag,str) or node.tag in ('script','style'):continue
        if node.tag in ('button','a'):continue
        if node.text and (result:=match_copy(node.text.strip(),rows)) is not None:
            source=node.text.strip();value,visible=result
            if not visible and node.tag in ('p','h1','h2','h3','span','strong','small','div') and len(node)==0 and not node.get('id'):
                if node.getparent() is not None:node.drop_tree()
                continue
            node.text=node.text.replace(source,value if visible else '',1)
        if node.tail and (result:=match_copy(node.tail.strip(),rows)) is not None:
            source=node.tail.strip();value,visible=result
            node.tail=node.tail.replace(source,value if visible else '',1)
        for attr in ('placeholder','title','aria-label','alt'):
            source=node.get(attr)
            if source in rows:
                value,visible=resolve(source,rows)
                node.set(attr,value if visible else '')
    out=html.tostring(doc,method='html',encoding='unicode',doctype='<!doctype html>')
    return out.encode('utf-8') if isinstance(markup,bytes) else out

def app_markup(markup):
    return localized_markup(markup,overrides())
