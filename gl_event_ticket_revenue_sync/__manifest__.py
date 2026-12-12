# -*- coding: utf-8 -*-
{
    "name": "Groundlift Event Ticket Revenue Sync",
    "summary": "Getrennte Brutto-/Nettoquellen aus Verkauf und eigenständigem POS-Ticketverkauf.",
    "version": "19.0.1.2.0",
    "category": "Events",
    "author": "Groundlift",
    "license": "LGPL-3",
    "depends": [
        "event_sale", "pos_event", "pos_sale",
    ],
    "data": [
        "data/ir_cron.xml",
    ],
    "post_init_hook": "_post_init_hook",
    "installable": True,
    "application": False,
}
