import logging
from odoo import http
from odoo.http import request
from odoo.exceptions import UserError, AccessError, ValidationError
from ..models.consumption import require_operator

_logger = logging.getLogger(__name__)


def _positive_id(value, label):
    """Reject missing, non-numeric and non-positive required record IDs."""
    try:
        result = int(value)
        if result <= 0 or result > 2147483647:
            raise ValueError()
    except (ValueError, TypeError, OverflowError) as exc:
        raise UserError('%s fehlt oder ist ungültig. Bitte die Seite neu öffnen.' % label) from exc
    return result


class Consumption(http.Controller):
    @http.route(['/gl-consume','/gl-consume/internal','/gl-consume/event/<int:event_id>'],type='http',auth='user',methods=['GET'])
    def screen(self,event_id=0,pos_id=0,**kw):
        require_operator(request.env)
        mode='event' if event_id else 'internal' if request.httprequest.path.endswith('/internal') else 'choose'
        if event_id:
            event=request.env['gl.consume.event'].browse(event_id).exists()
            if not event: return request.not_found()
            event._check_operator()
        try: pos_id=_positive_id(pos_id, 'Kasse')
        except UserError: pos_id=0
        # Use the canonical Odoo 19 backend URL. Managers return directly to
        # the native event list, rather than to a potentially remembered URL action.
        backend_url = '/odoo'
        if request.env.user.has_group('stock.group_stock_manager'):
            backend_url = '/odoo/action-%d' % request.env.ref('gl_event_consumption.action_events').id
        response=request.render('gl_event_consumption.screen',{'mode':mode,'event_id':event_id,'pos_id':pos_id,'backend_url':backend_url})
        response.headers['Cache-Control']='no-store'
        return response

    @staticmethod
    def _configs():
        return request.env['gl.consume.config'].search([('company_id','=',request.env.company.id)])

    @staticmethod
    def _event(event_id):
        e=request.env['gl.consume.event'].browse(_positive_id(event_id, 'Strichliste')).exists()
        if not e: raise UserError('Strichliste nicht gefunden.')
        e._check_operator()
        return e

    @staticmethod
    def _config(config_id):
        config=request.env['gl.consume.config'].browse(_positive_id(config_id, 'Kassenkonfiguration')).exists()
        if not config or config not in Consumption._configs(): raise AccessError('Kasse nicht freigegeben.')
        return config

    @staticmethod
    def _event_data(e):
        return {'id':e.id,'name':e.name,'state':e.state,'mode':e.mode,'net':e.net_total,'gross':e.gross_total,'cost':e.cost_total,'flat':e.flat_total,'config':e.config_id.id,'lines':[{'id':l.product_id.id,'name':l.label,'qty':l.qty,'net':l.net_unit,'gross':l.gross_unit} for l in e.line_ids if l.qty>0], 'can_close':request.env.user.has_group('stock.group_stock_manager')}

    @http.route('/gl-consume/api',type='http',auth='user',methods=['POST'],csrf=True)
    def api(self,op=None,**kw):
        # HTTP form POST with standard CSRF, never accept public JSON or arbitrary model calls.
        require_operator(request.env)
        try:
            with request.env.cr.savepoint():
                env=request.env
                configs=self._configs()
                if op=='init':
                    events=[]
                    for e in env['gl.consume.event'].search([('company_id','=',env.company.id),('state','in',['open','closed'])]):
                        try: e._check_operator()
                        except AccessError: continue
                        events.append({'id':e.id,'name':e.name,'state':e.state,'config':e.config_id.id})
                    data={'configs':[{'id':c.id,'name':c.name,'pos':c.pos_id.id} for c in configs],'events':events,'currency':env.company.currency_id.name}
                elif op in ('catalog','status','tap','finish'):
                    # Legacy clients sent NaN for the absent event on the internal catalog.
                    # Only the read-only catalog accepts that optional sentinel.
                    event_arg = kw.get('event')
                    if op == 'catalog' and event_arg in (None, '', '0', 'NaN'):
                        e = False
                    else:
                        e = self._event(event_arg)
                    if op=='tap':
                        product=env['product.product'].browse(_positive_id(kw.get('product'), 'Produkt')).exists()
                        if not product: raise UserError('Produkt nicht gefunden.')
                        e._tap(product,int(kw['delta']),kw['token'])
                    if op=='finish': e.action_close()
                    if op=='catalog':
                        c=e.config_id if e else self._config(kw.get('config'))
                        products=[]
                        if not e or e.state=='open':
                            allowed=c._products()
                            for p in allowed:
                                line=e.line_ids.filtered(lambda l:l.product_id==p) if e else False
                                net,gross=(line.net_unit,line.gross_unit) if line else c._price(p,e.order_id.sudo() if e and e.order_id else False)[:2]
                                products.append({'id':p.id,'name':p.display_name,'cats':p.pos_categ_ids.ids,'net':net,'gross':gross})
                        cats=env['pos.category'].browse(list(set(i for p in products for i in p['cats'])))
                        data={'products':products,'categories':[{'id':cat.id,'name':cat.name,'color':cat.color if 'color' in cat._fields else 0} for cat in cats], 'event':self._event_data(e) if e else None,'pos':c.pos_id.id}
                    else: data={'event':self._event_data(e)}
                elif op=='take':
                    c=self._config(kw.get('config')); p=env['product.product'].browse(_positive_id(kw.get('product'), 'Produkt')).exists()
                    if not p: raise UserError('Produkt nicht gefunden.')
                    log=c._take(p,kw['token']); data={'message':'1 %s aus Bestand entfernt'%log.product_id.display_name}
                else: raise UserError('Unbekannte Aktion.')
            return request.make_json_response({'ok':True,**data},headers=[('Cache-Control','no-store')])
        except (UserError, AccessError, ValidationError) as exc:
            return request.make_json_response({'ok':False,'error':str(exc)},headers=[('Cache-Control','no-store')])
        except (ValueError, KeyError, TypeError):
            _logger.exception('Ungültige Strichlisten-Anfrage: %s', op)
            return request.make_json_response({'ok':False,'error':'Die Eingabe konnte nicht verarbeitet werden. Es wurde nichts gebucht. Bitte die Seite neu laden und die Auswahl prüfen.'},headers=[('Cache-Control','no-store')])
