from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
MIGRATION = ROOT / 'infra' / 'db' / '030_spatialledger_gis.sql'


def test_migration_030_enables_postgis_and_spatial_tables():
    text = MIGRATION.read_text(encoding='utf-8')
    assert 'CREATE EXTENSION IF NOT EXISTS postgis' in text
    assert 'CREATE TABLE public.property_locations' in text
    assert 'CREATE TABLE public.spatial_layers' in text
    assert 'CREATE TABLE public.spatial_features' in text
    assert 'CREATE TABLE public.spatial_exports' in text
    assert 'match_property_jurisdiction' in text
    assert 'property_spatial_proximity' in text
    assert 'title_verified boolean NOT NULL DEFAULT false CHECK (title_verified = false)' in text
    assert 'FORCE ROW LEVEL SECURITY' in text
    assert 'Bengaluru Urban' in text
    assert 'Hyderabad' in text
    assert 'bhoomi' not in text.lower()
    assert 'e-aasthi' not in text.lower()
    assert 'case_history.exported' in text
    assert 'spatial.layer_imported' in text


def test_migration_030_and_provision_runtime_expose_helpers():
    text = MIGRATION.read_text(encoding='utf-8')
    assert 'record_property_location(uuid, uuid, integer, text, numeric)' in text
    assert 'import_spatial_layer(uuid, uuid, text, text, text, integer, text, uuid, date, text, boolean)' in text
    assert 'record_spatial_feature(uuid, uuid, uuid, text, text)' in text
    assert 'match_property_jurisdiction(uuid, uuid, uuid)' in text
    assert 'property_spatial_proximity(uuid, uuid, numeric, text, uuid)' in text
    assert 'record_spatial_export(uuid, uuid, uuid, bytea)' in text
    migrate_py = (ROOT / 'scripts' / 'migrate.py').read_text(encoding='utf-8')
    assert 'record_property_location(uuid,uuid,integer,text,numeric)' in migrate_py
    assert 'import_spatial_layer(uuid,uuid,text,text,text,integer,text,uuid,date,text,boolean)' in migrate_py
    assert 'match_property_jurisdiction(uuid,uuid,uuid)' in migrate_py
    assert 'property_locations, spatial_layers, spatial_features, spatial_exports' in migrate_py
