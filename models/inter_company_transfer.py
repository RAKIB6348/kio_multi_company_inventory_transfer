# -*- coding: utf-8 -*-
from odoo import api, fields, models, _
from odoo.exceptions import UserError


class InterCompanyTransfer(models.Model):
    _name = "inter.company.transfer"
    _description = "Inter Company Inventory Transfer"
    _rec_name = 'company_id'
    _inherit = ['mail.thread', 'mail.activity.mixin']

    # ====================== Main Fields ======================

    name = fields.Char(
        string="Reference",
        copy=False,
        readonly=True,
        default=lambda self: _('New'),
        help="Unique reference for this transfer generated automatically.",
        tracking=True,
    )

    company_id = fields.Many2one(
        'res.company',
        string="Company From",
        help="Select the source company from where the products will be transferred.",
        tracking=True,
    )

    dest_company_id = fields.Many2one(
        "res.company",
        string="Company To",
        help="Select the destination company that will receive the transferred products.",
        tracking=True,
    )

    src_location_id = fields.Many2one(
        "stock.location",
        string="Source Location",
        domain="[('company_id', '=', company_id), ('usage', '=', 'internal')]",
        help="Choose the internal warehouse location from where products will be taken. "
             "Only internal locations belonging to the selected source company are shown.",
        tracking=True,
    )

    dest_location_id = fields.Many2one(
        "stock.location",
        string="Destination Location",
        domain="[('company_id', '=', dest_company_id), ('usage', '=', 'internal')]",
        help="Choose the internal warehouse location where products will be received. "
             "Only internal locations belonging to the selected destination company are shown.",
        tracking=True,
    )

    schedule_date = fields.Date(
        string="Schedule Date",
        help="The planned date on which this inter-company transfer should be executed. "
             "Generated pickings will also use this date as their scheduled date.",
        tracking=True,
    )

    internal_notes = fields.Text(
        string="Internal Notes",
        help="Use this section to record any internal comments, instructions, or "
             "additional information related to this transfer.",
        tracking=True,
    )

    line_ids = fields.One2many(
        "inter.company.transfer.line",
        "transfer_id",
        string="Transfer Lines",
        help="List of products to be transferred between the two companies.",
    )

    picking_ids = fields.One2many(
        "stock.picking",
        "inter_company_transfer_id",
        string="Inventory Movements",
        help="Stock pickings generated from this transfer.",
    )

    active = fields.Boolean(
        default=True,
        help="If unchecked, this transfer will be archived.",
        tracking=True,
    )

    state = fields.Selection(
        [
            ('draft', 'Draft'),
            ('in_progress', 'In Progress'),
            ('confirmed', 'Confirmed'),
            ('posted', 'Posted'),
            ('cancelled', 'Cancelled'),
        ],
        string="Status",
        default='draft',
        tracking=True,
        help="Indicates the current status of the inter-company transfer.",
    )

    # ====================== ORM Overrides ======================

    @api.model
    def create(self, vals):
        if vals.get('name', _('New')) == _('New'):
            vals['name'] = self.env['ir.sequence'].next_by_code(
                'inter.company.transfer'
            ) or _('New')
        return super().create(vals)

    # ====================== Helpers ======================

    def _get_internal_picking_type(self, company):
        """Get internal transfer picking type for given company or global."""
        PickingType = self.env['stock.picking.type']

        # 1st try: same company
        picking_type = PickingType.search([
            ('company_id', '=', company.id),
            ('code', '=', 'internal'),
        ], limit=1)

        # 2nd try: global (company_id is False)
        if not picking_type:
            picking_type = PickingType.search([
                ('company_id', '=', False),
                ('code', '=', 'internal'),
            ], limit=1)

        # Still nothing? create a basic internal picking type for the company
        if not picking_type:
            warehouse = self.env['stock.warehouse'].search([
                ('company_id', '=', company.id)
            ], limit=1)
            picking_type = PickingType.create({
                'name': _('%s Internal Transfers') % company.name,
                'code': 'internal',
                'sequence_code': 'ICT%s' % company.id,
                'company_id': company.id,
                'warehouse_id': warehouse.id if warehouse else False,
                'show_operations': True,
            })

        if not picking_type:
            raise UserError(_(
                "No internal picking type found for company %s.\n"
                "Please configure an Operation Type with code 'Internal Transfer'."
            ) % company.name)

        return picking_type

    def _get_transit_location(self):
        """Get a global transit location used for inter-company transfers."""
        Location = self.env['stock.location']
        location = Location.search([
            ('usage', '=', 'transit'),
            ('company_id', '=', False),
        ], limit=1)
        if location:
            return location

        # No shared transit location yet: create one under the generic stock
        # locations root so future transfers keep working automatically.
        parent_location = self.env.ref(
            'stock.stock_location_locations', raise_if_not_found=False
        )
        return Location.create({
            'name': _('Global Transit'),
            'usage': 'transit',
            'company_id': False,
            'location_id': parent_location.id if parent_location else False,
            'active': True,
        })

    # ====================== Button Actions ======================

    def action_check_availability(self):
        """Validate quantities before confirming transfer."""
        for transfer in self:
            if not transfer.line_ids:
                raise UserError(_("Please add at least one product line."))

            for line in transfer.line_ids:
                if line.qty_to_transfer <= 0:
                    raise UserError(_(
                        "Qty to Transfer must be greater than zero for product %s."
                    ) % (line.product_id.display_name,))

                if line.qty_to_transfer > line.qty_available:
                    raise UserError(_(
                        "Not enough stock available for product %s.\n"
                        "Requested: %s, Available: %s"
                    ) % (
                        line.product_id.display_name,
                        line.qty_to_transfer,
                        line.qty_available,
                    ))

        self.write({'state': 'in_progress'})
        return True

    def action_confirm(self):
        """Create TWO internal pickings (src & dest) using a transit location.
        Does NOT validate them yet – that is done by action_validate().
        """
        StockPicking = self.env['stock.picking']
        StockMove = self.env['stock.move']
        StockMoveLine = self.env['stock.move.line']

        for transfer in self:
            if transfer.state != 'in_progress':
                raise UserError(_("You can only confirm transfers that are In Progress."))

            if not transfer.line_ids:
                raise UserError(_("Please add at least one product line before confirming."))

            if not transfer.src_location_id or not transfer.dest_location_id:
                raise UserError(_("Please set both Source and Destination locations."))

            if not transfer.company_id or not transfer.dest_company_id:
                raise UserError(_("Both source and destination companies must be set."))

            # 0) Transit location (global, no company)
            transit_location = transfer._get_transit_location()

            # 1) Picking types for both companies
            src_picking_type = transfer._get_internal_picking_type(transfer.company_id)
            dest_picking_type = transfer._get_internal_picking_type(transfer.dest_company_id)

            # 2) Source company picking: SRC → TRANSIT
            src_picking_vals = {
                'picking_type_id': src_picking_type.id,
                'location_id': transfer.src_location_id.id,
                'location_dest_id': transit_location.id,
                'company_id': transfer.company_id.id,
                'origin': transfer.name,
                'scheduled_date': transfer.schedule_date or fields.Date.context_today(self),
                'inter_company_transfer_id': transfer.id,
            }
            src_picking = StockPicking.create(src_picking_vals)

            # 3) Destination company picking: TRANSIT → DEST
            dest_picking_vals = {
                'picking_type_id': dest_picking_type.id,
                'location_id': transit_location.id,
                'location_dest_id': transfer.dest_location_id.id,
                'company_id': transfer.dest_company_id.id,
                'origin': transfer.name,
                'scheduled_date': transfer.schedule_date or fields.Date.context_today(self),
                'inter_company_transfer_id': transfer.id,
            }
            dest_picking = StockPicking.create(dest_picking_vals)

            # 4) প্রতিটা line এর জন্য দুইটা move তৈরি করি (source+dest)
            for line in transfer.line_ids:
                if line.qty_to_transfer <= 0:
                    continue

                # Source picking move
                src_move = StockMove.create({
                    'name': line.product_id.display_name,
                    'product_id': line.product_id.id,
                    'product_uom_qty': line.qty_to_transfer,
                    'product_uom': line.product_uom_id.id,
                    'location_id': transfer.src_location_id.id,
                    'location_dest_id': transit_location.id,
                    'picking_id': src_picking.id,
                    'company_id': transfer.company_id.id,
                })
                StockMoveLine.create({
                    'move_id': src_move.id,
                    'picking_id': src_picking.id,
                    'product_id': line.product_id.id,
                    'product_uom_id': line.product_uom_id.id,
                    'location_id': transfer.src_location_id.id,
                    'location_dest_id': transit_location.id,
                    'quantity': line.qty_to_transfer,
                    'company_id': transfer.company_id.id,
                })

                # Destination picking move
                dest_move = StockMove.create({
                    'name': line.product_id.display_name,
                    'product_id': line.product_id.id,
                    'product_uom_qty': line.qty_to_transfer,
                    'product_uom': line.product_uom_id.id,
                    'location_id': transit_location.id,
                    'location_dest_id': transfer.dest_location_id.id,
                    'picking_id': dest_picking.id,
                    'company_id': transfer.dest_company_id.id,
                })
                StockMoveLine.create({
                    'move_id': dest_move.id,
                    'picking_id': dest_picking.id,
                    'product_id': line.product_id.id,
                    'product_uom_id': line.product_uom_id.id,
                    'location_id': transit_location.id,
                    'location_dest_id': transfer.dest_location_id.id,
                    'quantity': line.qty_to_transfer,
                    'company_id': transfer.dest_company_id.id,
                })

            # 5) Confirm pickings but don't validate yet
            for picking in (src_picking, dest_picking):
                picking.action_confirm()

            # 6) Move to 'confirmed' so Validate button appears
            transfer.state = 'confirmed'

        return True


    def action_validate(self):
        """Using the Validate button, validate all related inventory moves.

        - Calls standard button_validate() on each picking
        - Auto-processes immediate/backorder wizards
        - Updates line qty_reserved / qty_done
        - Marks transfer as Posted
        """
        for transfer in self:
            if transfer.state != 'confirmed':
                raise UserError(_("You can only validate transfers that are Confirmed."))

            if not transfer.picking_ids:
                raise UserError(_("No inventory pickings found to validate."))

            # 1) Validate all related pickings
            for picking in transfer.picking_ids:
                # skip already done/cancelled pickings
                if picking.state in ('done', 'cancel'):
                    continue

                # optional: reserve stock first
                picking.action_assign()

                # call standard validation
                res = picking.button_validate()

                # If Odoo returns a wizard (immediate transfer / backorder),
                # process it automatically so we fully finish in code.
                if isinstance(res, dict):
                    model = res.get('res_model')
                    res_id = res.get('res_id')
                    if model == 'stock.immediate.transfer':
                        wizard = self.env[model].browse(res_id)
                        wizard.process()
                    elif model == 'stock.backorder.confirmation':
                        wizard = self.env[model].browse(res_id)
                        wizard.process()

            # 2) Update transfer lines (simple full-qty case)
            for line in transfer.line_ids:
                line.qty_reserved = line.qty_to_transfer
                line.qty_done = line.qty_to_transfer

            # 3) Mark transfer as posted (final)
            transfer.state = 'posted'

        return True


    def action_view_inventory_movements(self):
        """Smart button: open related pickings."""
        self.ensure_one()
        action = self.env["ir.actions.act_window"]._for_xml_id("stock.action_picking_tree_all")
        action["domain"] = [("id", "in", self.picking_ids.ids)]
        action["context"] = {
            "default_inter_company_transfer_id": self.id,
        }
        return action


class StockPicking(models.Model):
    _inherit = "stock.picking"

    inter_company_transfer_id = fields.Many2one(
        "inter.company.transfer",
        string="Inter-Company Transfer",
        help="Transfer document that created this picking.",
    )
