"""add_suppliers_and_multi_tenant_integrity

Revision ID: b874afe61269
Revises: 3a1baf3cb744
Create Date: 2026-12-22 00:25:50.867698

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'b874afe61269'
down_revision: Union[str, Sequence[str], None] = '3a1baf3cb744'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    # 1. Businesses: contact, currency, and active status
    op.add_column('businesses', sa.Column('email', sa.String(length=255), nullable=True))
    op.add_column('businesses', sa.Column('phone', sa.String(length=30), nullable=True))
    op.add_column(
        'businesses',
        sa.Column('currency_code', sa.String(length=3), nullable=False, server_default='AED'),
    )
    op.add_column(
        'businesses',
        sa.Column('is_active', sa.Boolean(), nullable=False, server_default=sa.true()),
    )
    op.alter_column('businesses', 'currency_code', server_default=None)
    op.alter_column('businesses', 'is_active', server_default=None)

    # 2. Business memberships: active flag, role constraint, lookup index
    op.add_column(
        'business_memberships',
        sa.Column('is_active', sa.Boolean(), nullable=False, server_default=sa.true()),
    )
    op.alter_column('business_memberships', 'is_active', server_default=None)
    op.execute("UPDATE business_memberships SET role = 'STAFF' WHERE role = 'member'")
    op.create_check_constraint(
        'ck_business_membership_valid_role',
        'business_memberships',
        "role IN ('OWNER', 'ADMIN', 'MANAGER', 'STAFF')",
    )
    op.create_index(
        'ix_business_memberships_user_business',
        'business_memberships',
        ['user_id', 'business_id'],
        unique=False,
    )

    # 3. Parent composite unique constraints required for multi-tenant composite FKs
    op.create_unique_constraint(
        'uq_product_category_business_id_id',
        'product_categories',
        ['business_id', 'id'],
    )
    op.create_unique_constraint(
        'uq_product_business_id_id',
        'products',
        ['business_id', 'id'],
    )
    op.create_unique_constraint(
        'uq_inventory_location_business_id_id',
        'inventory_locations',
        ['business_id', 'id'],
    )

    # 4. Suppliers table
    op.create_table(
        'suppliers',
        sa.Column('id', sa.Uuid(), nullable=False),
        sa.Column('business_id', sa.Uuid(), nullable=False),
        sa.Column('name', sa.String(length=200), nullable=False),
        sa.Column('email', sa.String(length=255), nullable=True),
        sa.Column('phone', sa.String(length=30), nullable=True),
        sa.Column('address', sa.Text(), nullable=True),
        sa.Column('is_active', sa.Boolean(), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(['business_id'], ['businesses.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('business_id', 'id', name='uq_supplier_business_id_id'),
        sa.UniqueConstraint('business_id', 'name', name='uq_supplier_business_name'),
    )
    op.create_index(op.f('ix_suppliers_business_id'), 'suppliers', ['business_id'], unique=False)

    # 5. Products: preferred_supplier_id, composite FKs, and value checks
    op.add_column('products', sa.Column('preferred_supplier_id', sa.Uuid(), nullable=True))
    op.create_index(
        op.f('ix_products_preferred_supplier_id'),
        'products',
        ['preferred_supplier_id'],
        unique=False,
    )
    op.create_index(
        'ix_products_business_category',
        'products',
        ['business_id', 'category_id'],
        unique=False,
    )
    op.drop_constraint('products_category_id_fkey', 'products', type_='foreignkey')
    op.create_foreign_key(
        'fk_products_business_category',
        'products',
        'product_categories',
        ['business_id', 'category_id'],
        ['business_id', 'id'],
        ondelete='RESTRICT',
    )
    op.create_foreign_key(
        'fk_products_business_preferred_supplier',
        'products',
        'suppliers',
        ['business_id', 'preferred_supplier_id'],
        ['business_id', 'id'],
        ondelete='RESTRICT',
    )
    op.create_check_constraint(
        'ck_product_unit_cost_nonnegative',
        'products',
        'unit_cost IS NULL OR unit_cost >= 0',
    )
    op.create_check_constraint(
        'ck_product_selling_price_nonnegative',
        'products',
        'selling_price IS NULL OR selling_price >= 0',
    )
    op.create_check_constraint(
        'ck_product_reorder_point_nonnegative',
        'products',
        'reorder_point >= 0',
    )
    op.create_check_constraint(
        'ck_product_target_gte_reorder_point',
        'products',
        'target_stock_quantity >= reorder_point',
    )

    # 6. Supplier products table
    op.create_table(
        'supplier_products',
        sa.Column('id', sa.Uuid(), nullable=False),
        sa.Column('business_id', sa.Uuid(), nullable=False),
        sa.Column('supplier_id', sa.Uuid(), nullable=False),
        sa.Column('product_id', sa.Uuid(), nullable=False),
        sa.Column('supplier_sku', sa.String(length=100), nullable=True),
        sa.Column('unit_price', sa.Numeric(precision=19, scale=4), nullable=False),
        sa.Column('minimum_order_quantity', sa.Numeric(precision=18, scale=3), nullable=False),
        sa.Column('pack_size', sa.Numeric(precision=18, scale=3), nullable=False),
        sa.Column('lead_time_days', sa.Integer(), nullable=False),
        sa.Column('availability_status', sa.String(length=30), nullable=False),
        sa.Column('price_effective_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint('unit_price >= 0', name='ck_supplier_product_unit_price_nonnegative'),
        sa.CheckConstraint('minimum_order_quantity > 0', name='ck_supplier_product_moq_positive'),
        sa.CheckConstraint('pack_size > 0', name='ck_supplier_product_pack_size_positive'),
        sa.CheckConstraint('lead_time_days >= 0', name='ck_supplier_product_lead_time_nonnegative'),
        sa.CheckConstraint(
            "availability_status IN ('AVAILABLE', 'LIMITED', 'UNAVAILABLE', 'DISCONTINUED')",
            name='ck_supplier_product_availability_status',
        ),
        sa.ForeignKeyConstraint(['business_id'], ['businesses.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(
            ['business_id', 'product_id'],
            ['products.business_id', 'products.id'],
            ondelete='CASCADE',
            name='fk_supplier_products_business_product',
        ),
        sa.ForeignKeyConstraint(
            ['business_id', 'supplier_id'],
            ['suppliers.business_id', 'suppliers.id'],
            ondelete='CASCADE',
            name='fk_supplier_products_business_supplier',
        ),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint(
            'business_id',
            'supplier_id',
            'product_id',
            name='uq_supplier_product_business_supplier_product',
        ),
    )
    op.create_index(
        op.f('ix_supplier_products_business_id'),
        'supplier_products',
        ['business_id'],
        unique=False,
    )
    op.create_index(
        'ix_supplier_products_business_product_supplier',
        'supplier_products',
        ['business_id', 'product_id', 'supplier_id'],
        unique=False,
    )
    op.create_index(
        op.f('ix_supplier_products_product_id'),
        'supplier_products',
        ['product_id'],
        unique=False,
    )
    op.create_index(
        op.f('ix_supplier_products_supplier_id'),
        'supplier_products',
        ['supplier_id'],
        unique=False,
    )

    # 7. Inventory stock: composite FKs
    op.drop_constraint('inventory_stock_product_id_fkey', 'inventory_stock', type_='foreignkey')
    op.drop_constraint('inventory_stock_location_id_fkey', 'inventory_stock', type_='foreignkey')
    op.create_foreign_key(
        'fk_inventory_stock_business_product',
        'inventory_stock',
        'products',
        ['business_id', 'product_id'],
        ['business_id', 'id'],
        ondelete='CASCADE',
    )
    op.create_foreign_key(
        'fk_inventory_stock_business_location',
        'inventory_stock',
        'inventory_locations',
        ['business_id', 'location_id'],
        ['business_id', 'id'],
        ondelete='CASCADE',
    )

    # 8. Inventory movements: performed_by, composite FKs, and history index
    op.add_column('inventory_movements', sa.Column('performed_by', sa.Uuid(), nullable=True))
    op.create_index(
        op.f('ix_inventory_movements_performed_by'),
        'inventory_movements',
        ['performed_by'],
        unique=False,
    )
    op.create_index(
        'ix_inventory_movements_business_product_created',
        'inventory_movements',
        ['business_id', 'product_id', 'created_at'],
        unique=False,
    )
    op.drop_constraint('inventory_movements_product_id_fkey', 'inventory_movements', type_='foreignkey')
    op.drop_constraint('inventory_movements_location_id_fkey', 'inventory_movements', type_='foreignkey')
    op.create_foreign_key(
        'fk_inventory_movements_performed_by',
        'inventory_movements',
        'users',
        ['performed_by'],
        ['id'],
        ondelete='SET NULL',
    )
    op.create_foreign_key(
        'fk_inventory_movements_business_product',
        'inventory_movements',
        'products',
        ['business_id', 'product_id'],
        ['business_id', 'id'],
        ondelete='RESTRICT',
    )
    op.create_foreign_key(
        'fk_inventory_movements_business_location',
        'inventory_movements',
        'inventory_locations',
        ['business_id', 'location_id'],
        ['business_id', 'id'],
        ondelete='RESTRICT',
    )


def downgrade() -> None:
    """Downgrade schema."""
    # 8. Revert inventory movements
    op.drop_constraint('fk_inventory_movements_business_location', 'inventory_movements', type_='foreignkey')
    op.drop_constraint('fk_inventory_movements_business_product', 'inventory_movements', type_='foreignkey')
    op.drop_constraint('fk_inventory_movements_performed_by', 'inventory_movements', type_='foreignkey')
    op.create_foreign_key(
        'inventory_movements_location_id_fkey',
        'inventory_movements',
        'inventory_locations',
        ['location_id'],
        ['id'],
        ondelete='RESTRICT',
    )
    op.create_foreign_key(
        'inventory_movements_product_id_fkey',
        'inventory_movements',
        'products',
        ['product_id'],
        ['id'],
        ondelete='RESTRICT',
    )
    op.drop_index('ix_inventory_movements_business_product_created', table_name='inventory_movements')
    op.drop_index(op.f('ix_inventory_movements_performed_by'), table_name='inventory_movements')
    op.drop_column('inventory_movements', 'performed_by')

    # 7. Revert inventory stock
    op.drop_constraint('fk_inventory_stock_business_location', 'inventory_stock', type_='foreignkey')
    op.drop_constraint('fk_inventory_stock_business_product', 'inventory_stock', type_='foreignkey')
    op.create_foreign_key(
        'inventory_stock_location_id_fkey',
        'inventory_stock',
        'inventory_locations',
        ['location_id'],
        ['id'],
        ondelete='CASCADE',
    )
    op.create_foreign_key(
        'inventory_stock_product_id_fkey',
        'inventory_stock',
        'products',
        ['product_id'],
        ['id'],
        ondelete='CASCADE',
    )

    # 6. Drop supplier_products
    op.drop_index(op.f('ix_supplier_products_supplier_id'), table_name='supplier_products')
    op.drop_index(op.f('ix_supplier_products_product_id'), table_name='supplier_products')
    op.drop_index('ix_supplier_products_business_product_supplier', table_name='supplier_products')
    op.drop_index(op.f('ix_supplier_products_business_id'), table_name='supplier_products')
    op.drop_table('supplier_products')

    # 5. Revert products
    op.drop_constraint('ck_product_target_gte_reorder_point', 'products', type_='check')
    op.drop_constraint('ck_product_reorder_point_nonnegative', 'products', type_='check')
    op.drop_constraint('ck_product_selling_price_nonnegative', 'products', type_='check')
    op.drop_constraint('ck_product_unit_cost_nonnegative', 'products', type_='check')
    op.drop_constraint('fk_products_business_preferred_supplier', 'products', type_='foreignkey')
    op.drop_constraint('fk_products_business_category', 'products', type_='foreignkey')
    op.create_foreign_key(
        'products_category_id_fkey',
        'products',
        'product_categories',
        ['category_id'],
        ['id'],
        ondelete='SET NULL',
    )
    op.drop_index('ix_products_business_category', table_name='products')
    op.drop_index(op.f('ix_products_preferred_supplier_id'), table_name='products')
    op.drop_column('products', 'preferred_supplier_id')

    # 4. Drop suppliers
    op.drop_index(op.f('ix_suppliers_business_id'), table_name='suppliers')
    op.drop_table('suppliers')

    # 3. Drop parent composite unique constraints
    op.drop_constraint('uq_inventory_location_business_id_id', 'inventory_locations', type_='unique')
    op.drop_constraint('uq_product_business_id_id', 'products', type_='unique')
    op.drop_constraint('uq_product_category_business_id_id', 'product_categories', type_='unique')

    # 2. Revert business_memberships
    op.drop_index('ix_business_memberships_user_business', table_name='business_memberships')
    op.drop_constraint('ck_business_membership_valid_role', 'business_memberships', type_='check')
    op.drop_column('business_memberships', 'is_active')

    # 1. Revert businesses
    op.drop_column('businesses', 'is_active')
    op.drop_column('businesses', 'currency_code')
    op.drop_column('businesses', 'phone')
    op.drop_column('businesses', 'email')
