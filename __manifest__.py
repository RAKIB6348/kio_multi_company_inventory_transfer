# -*- coding: utf-8 -*-
{
    'name': "Multi Company Inventory Trunsfer",

    'summary': "Multi Company Inventory Trunsfer",

    'description': """
Multi Company Inventory Trunsfer
    """,

    'author': "Kendroo LTD",
    'website': "https://www.kendroo.io",

    
    'category': 'stock',
    'version': '0.1',

    'depends': ['base','stock', 'mail'],

    'data': [
        'security/ir.model.access.csv',

        'data/ir_sequence.xml',

        'views/inter_company_transfer_views.xml',

    ],
    'demo': [
        'demo/demo.xml',
    ],
}

