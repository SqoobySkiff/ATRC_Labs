from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision: str = '40c1319f9881'
down_revision: Union[str, Sequence[str], None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

def upgrade() -> None:
    op.create_table('items',
    sa.Column('id', sa.UUID(), nullable=False),
    sa.Column('sku', sa.String(length=64), nullable=False),
    sa.Column('name_uk', sa.String(length=200), nullable=False),
    sa.Column('name_en', sa.String(length=200), nullable=False),
    sa.Column('category', sa.String(length=100), nullable=False),
    sa.Column('expected_height_mm', sa.Integer(), nullable=False),
    sa.Column('height_tolerance_mm', sa.Integer(), nullable=False),
    sa.Column('description', sa.Text(), nullable=True),
    sa.Column('is_active', sa.Boolean(), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_items'))
    )
    op.create_index(op.f('ix_items_sku'), 'items', ['sku'], unique=True)
    op.create_table('racks',
    sa.Column('id', sa.UUID(), nullable=False),
    sa.Column('code', sa.String(length=64), nullable=False),
    sa.Column('name', sa.String(length=200), nullable=False),
    sa.Column('location', sa.String(length=255), nullable=False),
    sa.Column('rows_count', sa.Integer(), nullable=False),
    sa.Column('cols_count', sa.Integer(), nullable=False),
    sa.Column('ble_mac_address', sa.String(length=32), nullable=False),
    sa.Column('device_token_hash', sa.String(length=64), nullable=False),
    sa.Column('firmware_version', sa.String(length=32), nullable=False),
    sa.Column('status', sa.String(length=32), nullable=False),
    sa.Column('last_seen_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_racks')),
    sa.UniqueConstraint('ble_mac_address', name=op.f('uq_racks_ble_mac_address'))
    )
    op.create_index(op.f('ix_racks_code'), 'racks', ['code'], unique=True)
    op.create_table('users',
    sa.Column('id', sa.UUID(), nullable=False),
    sa.Column('email', sa.String(length=255), nullable=False),
    sa.Column('full_name', sa.String(length=200), nullable=False),
    sa.Column('public_label', sa.String(length=40), nullable=False),
    sa.Column('password_hash', sa.String(length=255), nullable=False),
    sa.Column('role', sa.String(length=32), nullable=False),
    sa.Column('preferred_locale', sa.String(length=8), nullable=False),
    sa.Column('unit_system', sa.String(length=16), nullable=False),
    sa.Column('timezone', sa.String(length=64), nullable=False),
    sa.Column('is_active', sa.Boolean(), nullable=False),
    sa.Column('is_anonymized', sa.Boolean(), nullable=False),
    sa.Column('gdpr_consent_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_users')),
    sa.UniqueConstraint('public_label', name=op.f('uq_users_public_label'))
    )
    op.create_index(op.f('ix_users_email'), 'users', ['email'], unique=True)
    op.create_table('audit_logs',
    sa.Column('id', sa.UUID(), nullable=False),
    sa.Column('actor_user_id', sa.UUID(), nullable=True),
    sa.Column('action_type', sa.String(length=64), nullable=False),
    sa.Column('target_entity', sa.String(length=128), nullable=False),
    sa.Column('details_json', postgresql.JSONB(astext_type=sa.Text()), nullable=True),
    sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
    sa.ForeignKeyConstraint(['actor_user_id'], ['users.id'], name=op.f('fk_audit_logs_actor_user_id_users'), ondelete='SET NULL'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_audit_logs'))
    )
    op.create_index(op.f('ix_audit_logs_action_type'), 'audit_logs', ['action_type'], unique=False)
    op.create_index(op.f('ix_audit_logs_actor_user_id'), 'audit_logs', ['actor_user_id'], unique=False)
    op.create_table('cells',
    sa.Column('id', sa.UUID(), nullable=False),
    sa.Column('rack_id', sa.UUID(), nullable=False),
    sa.Column('cell_code', sa.String(length=16), nullable=False),
    sa.Column('row_index', sa.Integer(), nullable=False),
    sa.Column('col_index', sa.Integer(), nullable=False),
    sa.Column('qr_token', sa.String(length=96), nullable=False),
    sa.Column('max_height_mm', sa.Integer(), nullable=False),
    sa.Column('baseline_mm', sa.Integer(), nullable=False),
    sa.Column('threshold_delta_mm', sa.Integer(), nullable=False),
    sa.Column('hysteresis_mm', sa.Integer(), nullable=False),
    sa.Column('debounce_ms', sa.Integer(), nullable=False),
    sa.Column('last_distance_mm', sa.Integer(), nullable=True),
    sa.Column('physical_state', sa.String(length=32), nullable=False),
    sa.Column('logical_status', sa.String(length=32), nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), nullable=False),
    sa.ForeignKeyConstraint(['rack_id'], ['racks.id'], name=op.f('fk_cells_rack_id_racks'), ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_cells')),
    sa.UniqueConstraint('rack_id', 'cell_code', name='uq_cells_rack_code'),
    sa.UniqueConstraint('rack_id', 'row_index', 'col_index', name='uq_cells_rack_position')
    )
    op.create_index(op.f('ix_cells_qr_token'), 'cells', ['qr_token'], unique=True)
    op.create_index(op.f('ix_cells_rack_id'), 'cells', ['rack_id'], unique=False)
    op.create_table('system_settings',
    sa.Column('key', sa.String(length=100), nullable=False),
    sa.Column('value_json', postgresql.JSONB(astext_type=sa.Text()), nullable=False),
    sa.Column('category', sa.String(length=64), nullable=False),
    sa.Column('description_uk', sa.Text(), nullable=False),
    sa.Column('updated_by_id', sa.UUID(), nullable=True),
    sa.Column('updated_at', sa.DateTime(timezone=True), nullable=False),
    sa.ForeignKeyConstraint(['updated_by_id'], ['users.id'], name=op.f('fk_system_settings_updated_by_id_users'), ondelete='SET NULL'),
    sa.PrimaryKeyConstraint('key', name=op.f('pk_system_settings'))
    )
    op.create_table('bookings',
    sa.Column('id', sa.UUID(), nullable=False),
    sa.Column('cell_id', sa.UUID(), nullable=False),
    sa.Column('item_id', sa.UUID(), nullable=False),
    sa.Column('user_id', sa.UUID(), nullable=True),
    sa.Column('booked_by_label', sa.String(length=64), nullable=False),
    sa.Column('start_time', sa.DateTime(timezone=True), nullable=False),
    sa.Column('end_time', sa.DateTime(timezone=True), nullable=False),
    sa.Column('status', sa.String(length=32), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
    sa.CheckConstraint('end_time > start_time', name=op.f('ck_bookings_end_after_start')),
    sa.ForeignKeyConstraint(['cell_id'], ['cells.id'], name=op.f('fk_bookings_cell_id_cells'), ondelete='CASCADE'),
    sa.ForeignKeyConstraint(['item_id'], ['items.id'], name=op.f('fk_bookings_item_id_items'), ondelete='RESTRICT'),
    sa.ForeignKeyConstraint(['user_id'], ['users.id'], name=op.f('fk_bookings_user_id_users'), ondelete='SET NULL'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_bookings'))
    )
    op.create_index(op.f('ix_bookings_cell_id'), 'bookings', ['cell_id'], unique=False)
    op.create_index(op.f('ix_bookings_item_id'), 'bookings', ['item_id'], unique=False)
    op.create_index(op.f('ix_bookings_status'), 'bookings', ['status'], unique=False)
    op.create_index(op.f('ix_bookings_user_id'), 'bookings', ['user_id'], unique=False)
    op.create_table('calibration_logs',
    sa.Column('id', sa.UUID(), nullable=False),
    sa.Column('cell_id', sa.UUID(), nullable=False),
    sa.Column('performed_by_id', sa.UUID(), nullable=True),
    sa.Column('prev_baseline_mm', sa.Integer(), nullable=False),
    sa.Column('new_baseline_mm', sa.Integer(), nullable=False),
    sa.Column('threshold_delta_mm', sa.Integer(), nullable=False),
    sa.Column('hysteresis_mm', sa.Integer(), nullable=False),
    sa.Column('debounce_ms', sa.Integer(), nullable=False),
    sa.Column('sample_sigma_mm', sa.Float(), nullable=True),
    sa.Column('source', sa.String(length=24), nullable=False),
    sa.Column('calibrated_at', sa.DateTime(timezone=True), nullable=False),
    sa.ForeignKeyConstraint(['cell_id'], ['cells.id'], name=op.f('fk_calibration_logs_cell_id_cells'), ondelete='CASCADE'),
    sa.ForeignKeyConstraint(['performed_by_id'], ['users.id'], name=op.f('fk_calibration_logs_performed_by_id_users'), ondelete='SET NULL'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_calibration_logs'))
    )
    op.create_index(op.f('ix_calibration_logs_cell_id'), 'calibration_logs', ['cell_id'], unique=False)
    op.create_table('telemetry_readings',
    sa.Column('id', sa.UUID(), nullable=False),
    sa.Column('cell_id', sa.UUID(), nullable=False),
    sa.Column('ingestion_mode', sa.String(length=16), nullable=False),
    sa.Column('distance_mm', sa.Integer(), nullable=False),
    sa.Column('baseline_mm', sa.Integer(), nullable=False),
    sa.Column('estimated_height_mm', sa.Integer(), nullable=False),
    sa.Column('is_present', sa.Boolean(), nullable=False),
    sa.Column('sigma_mm', sa.Float(), nullable=True),
    sa.Column('signal_quality', sa.Float(), nullable=True),
    sa.Column('recorded_at', sa.DateTime(timezone=True), nullable=False),
    sa.Column('received_at', sa.DateTime(timezone=True), nullable=False),
    sa.ForeignKeyConstraint(['cell_id'], ['cells.id'], name=op.f('fk_telemetry_readings_cell_id_cells'), ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_telemetry_readings')),
    sa.UniqueConstraint('cell_id', 'recorded_at', name='uq_telemetry_cell_recorded_at')
    )
    op.create_index(op.f('ix_telemetry_readings_cell_id'), 'telemetry_readings', ['cell_id'], unique=False)
    op.create_index(op.f('ix_telemetry_readings_recorded_at'), 'telemetry_readings', ['recorded_at'], unique=False)
    op.create_table('usage_aggregates',
    sa.Column('id', sa.UUID(), nullable=False),
    sa.Column('cell_id', sa.UUID(), nullable=False),
    sa.Column('period_date', sa.Date(), nullable=False),
    sa.Column('period_hour', sa.SmallInteger(), nullable=True),
    sa.Column('occupancy_rate_pct', sa.Float(), nullable=False),
    sa.Column('idle_booking_ratio_pct', sa.Float(), nullable=False),
    sa.Column('space_utilization_pct', sa.Float(), nullable=False),
    sa.Column('turnover_count', sa.Integer(), nullable=False),
    sa.Column('avg_duration_sec', sa.Integer(), nullable=False),
    sa.Column('discrepancy_count', sa.Integer(), nullable=False),
    sa.ForeignKeyConstraint(['cell_id'], ['cells.id'], name=op.f('fk_usage_aggregates_cell_id_cells'), ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_usage_aggregates')),
    sa.UniqueConstraint('cell_id', 'period_date', 'period_hour', name='uq_usage_cell_period')
    )
    op.create_index(op.f('ix_usage_aggregates_cell_id'), 'usage_aggregates', ['cell_id'], unique=False)
    op.create_index(op.f('ix_usage_aggregates_period_date'), 'usage_aggregates', ['period_date'], unique=False)
    op.create_table('discrepancies',
    sa.Column('id', sa.UUID(), nullable=False),
    sa.Column('cell_id', sa.UUID(), nullable=False),
    sa.Column('booking_id', sa.UUID(), nullable=True),
    sa.Column('rule_code', sa.String(length=48), nullable=False),
    sa.Column('severity', sa.String(length=16), nullable=False),
    sa.Column('status', sa.String(length=16), nullable=False),
    sa.Column('context_snapshot', postgresql.JSONB(astext_type=sa.Text()), nullable=True),
    sa.Column('llm_root_cause', sa.String(length=64), nullable=True),
    sa.Column('llm_confidence', sa.Float(), nullable=True),
    sa.Column('llm_explanation_uk', sa.Text(), nullable=True),
    sa.Column('llm_recommendation_uk', sa.Text(), nullable=True),
    sa.Column('llm_suggested_fix', postgresql.JSONB(astext_type=sa.Text()), nullable=True),
    sa.Column('detected_at', sa.DateTime(timezone=True), nullable=False),
    sa.Column('resolved_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('resolved_by_id', sa.UUID(), nullable=True),
    sa.ForeignKeyConstraint(['booking_id'], ['bookings.id'], name=op.f('fk_discrepancies_booking_id_bookings'), ondelete='SET NULL'),
    sa.ForeignKeyConstraint(['cell_id'], ['cells.id'], name=op.f('fk_discrepancies_cell_id_cells'), ondelete='CASCADE'),
    sa.ForeignKeyConstraint(['resolved_by_id'], ['users.id'], name=op.f('fk_discrepancies_resolved_by_id_users'), ondelete='SET NULL'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_discrepancies'))
    )
    op.create_index(op.f('ix_discrepancies_cell_id'), 'discrepancies', ['cell_id'], unique=False)
    op.create_index(op.f('ix_discrepancies_rule_code'), 'discrepancies', ['rule_code'], unique=False)
    op.create_index(op.f('ix_discrepancies_status'), 'discrepancies', ['status'], unique=False)
    op.create_table('placement_events',
    sa.Column('id', sa.UUID(), nullable=False),
    sa.Column('booking_id', sa.UUID(), nullable=False),
    sa.Column('cell_id', sa.UUID(), nullable=False),
    sa.Column('actor_user_id', sa.UUID(), nullable=True),
    sa.Column('event_type', sa.String(length=32), nullable=False),
    sa.Column('source_channel', sa.String(length=32), nullable=False),
    sa.Column('measured_distance_mm', sa.Integer(), nullable=True),
    sa.Column('sensor_verified', sa.Boolean(), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
    sa.ForeignKeyConstraint(['actor_user_id'], ['users.id'], name=op.f('fk_placement_events_actor_user_id_users'), ondelete='SET NULL'),
    sa.ForeignKeyConstraint(['booking_id'], ['bookings.id'], name=op.f('fk_placement_events_booking_id_bookings'), ondelete='CASCADE'),
    sa.ForeignKeyConstraint(['cell_id'], ['cells.id'], name=op.f('fk_placement_events_cell_id_cells'), ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_placement_events'))
    )
    op.create_index(op.f('ix_placement_events_booking_id'), 'placement_events', ['booking_id'], unique=False)
    op.create_index(op.f('ix_placement_events_cell_id'), 'placement_events', ['cell_id'], unique=False)
    op.create_table('state_transitions',
    sa.Column('id', sa.UUID(), nullable=False),
    sa.Column('cell_id', sa.UUID(), nullable=False),
    sa.Column('matched_booking_id', sa.UUID(), nullable=True),
    sa.Column('from_state', sa.String(length=32), nullable=False),
    sa.Column('to_state', sa.String(length=32), nullable=False),
    sa.Column('prev_distance_mm', sa.Integer(), nullable=False),
    sa.Column('new_distance_mm', sa.Integer(), nullable=False),
    sa.Column('derived_height_mm', sa.Integer(), nullable=False),
    sa.Column('stabilization_ms', sa.Integer(), nullable=False),
    sa.Column('occurred_at', sa.DateTime(timezone=True), nullable=False),
    sa.ForeignKeyConstraint(['cell_id'], ['cells.id'], name=op.f('fk_state_transitions_cell_id_cells'), ondelete='CASCADE'),
    sa.ForeignKeyConstraint(['matched_booking_id'], ['bookings.id'], name=op.f('fk_state_transitions_matched_booking_id_bookings'), ondelete='SET NULL'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_state_transitions')),
    sa.UniqueConstraint('cell_id', 'occurred_at', 'to_state', name='uq_transition_cell_time_state')
    )
    op.create_index(op.f('ix_state_transitions_cell_id'), 'state_transitions', ['cell_id'], unique=False)
    op.create_index(op.f('ix_state_transitions_occurred_at'), 'state_transitions', ['occurred_at'], unique=False)

def downgrade() -> None:
    op.drop_index(op.f('ix_state_transitions_occurred_at'), table_name='state_transitions')
    op.drop_index(op.f('ix_state_transitions_cell_id'), table_name='state_transitions')
    op.drop_table('state_transitions')
    op.drop_index(op.f('ix_placement_events_cell_id'), table_name='placement_events')
    op.drop_index(op.f('ix_placement_events_booking_id'), table_name='placement_events')
    op.drop_table('placement_events')
    op.drop_index(op.f('ix_discrepancies_status'), table_name='discrepancies')
    op.drop_index(op.f('ix_discrepancies_rule_code'), table_name='discrepancies')
    op.drop_index(op.f('ix_discrepancies_cell_id'), table_name='discrepancies')
    op.drop_table('discrepancies')
    op.drop_index(op.f('ix_usage_aggregates_period_date'), table_name='usage_aggregates')
    op.drop_index(op.f('ix_usage_aggregates_cell_id'), table_name='usage_aggregates')
    op.drop_table('usage_aggregates')
    op.drop_index(op.f('ix_telemetry_readings_recorded_at'), table_name='telemetry_readings')
    op.drop_index(op.f('ix_telemetry_readings_cell_id'), table_name='telemetry_readings')
    op.drop_table('telemetry_readings')
    op.drop_index(op.f('ix_calibration_logs_cell_id'), table_name='calibration_logs')
    op.drop_table('calibration_logs')
    op.drop_index(op.f('ix_bookings_user_id'), table_name='bookings')
    op.drop_index(op.f('ix_bookings_status'), table_name='bookings')
    op.drop_index(op.f('ix_bookings_item_id'), table_name='bookings')
    op.drop_index(op.f('ix_bookings_cell_id'), table_name='bookings')
    op.drop_table('bookings')
    op.drop_table('system_settings')
    op.drop_index(op.f('ix_cells_rack_id'), table_name='cells')
    op.drop_index(op.f('ix_cells_qr_token'), table_name='cells')
    op.drop_table('cells')
    op.drop_index(op.f('ix_audit_logs_actor_user_id'), table_name='audit_logs')
    op.drop_index(op.f('ix_audit_logs_action_type'), table_name='audit_logs')
    op.drop_table('audit_logs')
    op.drop_index(op.f('ix_users_email'), table_name='users')
    op.drop_table('users')
    op.drop_index(op.f('ix_racks_code'), table_name='racks')
    op.drop_table('racks')
    op.drop_index(op.f('ix_items_sku'), table_name='items')
    op.drop_table('items')
