# SpatialLedger

Open SpatialLedger from a private property record. The workspace records an approximate WGS 84 pin and accepts authorized overlay layers with a coordinate reference system, jurisdiction, a dated source, stated accuracy limits and a source-rights attestation. Features within a layer are supplied as GeoJSON in the layer's coordinate reference system. The active API contract lists the supported operations and input bounds.

The map plots PostGIS-derived nearby feature points relative to the property pin. The list shows the computed distance and source information. Coordinates displayed on the map are WGS 84. The proximity calculation uses the property pin's coordinate reference system and returns up to 100 nearest features inside the requested radius. A layer match describes overlap with the entered private overlay. It does not establish an official jurisdiction boundary or a title conclusion.

Use the PostGIS image in the root Compose configuration with active migrations through `030_spatialledger_gis.sql`. The map uses tenant membership and existing property access grants. Modifying a pin or layer requires fresh MFA plus a property edit grant. Approved coverage and independently verified source rights are release dependencies.
