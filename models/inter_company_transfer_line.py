from odoo import fields, models, api


class InterCompanyTransferLine(models.Model):
    _name = "inter.company.transfer.line"
    _description = "Inter Company Transfer Line"

    transfer_id = fields.Many2one(
        "inter.company.transfer",
        string="Transfer",
        required=True,
        ondelete="cascade",
    )

    product_id = fields.Many2one(
        "product.product",
        string="Product",
        required=True,
        domain=[("type", "in", ["product", "consu"])],
    )

    product_uom_id = fields.Many2one(
        "uom.uom",
        string="Unit of measurement",
        related="product_id.uom_id",
        readonly=True,
        store=True,
    )

    qty_available = fields.Float(
        string="Qty available",
        related="product_id.qty_available",
        readonly=True,
    )

    qty_to_transfer = fields.Float(
        string="Qty to Transfer",
        default=1.0,
    )

    qty_reserved = fields.Float(
        string="Qty Reserved",
        readonly=True,
    )

    qty_done = fields.Float(
        string="Qty Done",
        readonly=True,
    )