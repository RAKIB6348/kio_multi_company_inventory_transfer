# -*- coding: utf-8 -*-
# from odoo import http


# class KioMultiCompanyInventoryTransfer(http.Controller):
#     @http.route('/kio_multi_company_inventory_transfer/kio_multi_company_inventory_transfer', auth='public')
#     def index(self, **kw):
#         return "Hello, world"

#     @http.route('/kio_multi_company_inventory_transfer/kio_multi_company_inventory_transfer/objects', auth='public')
#     def list(self, **kw):
#         return http.request.render('kio_multi_company_inventory_transfer.listing', {
#             'root': '/kio_multi_company_inventory_transfer/kio_multi_company_inventory_transfer',
#             'objects': http.request.env['kio_multi_company_inventory_transfer.kio_multi_company_inventory_transfer'].search([]),
#         })

#     @http.route('/kio_multi_company_inventory_transfer/kio_multi_company_inventory_transfer/objects/<model("kio_multi_company_inventory_transfer.kio_multi_company_inventory_transfer"):obj>', auth='public')
#     def object(self, obj, **kw):
#         return http.request.render('kio_multi_company_inventory_transfer.object', {
#             'object': obj
#         })

