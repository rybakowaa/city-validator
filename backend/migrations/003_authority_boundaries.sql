ALTER TABLE authorities
    ADD COLUMN IF NOT EXISTS ons_code VARCHAR(20),
    ADD COLUMN IF NOT EXISTS boundary geometry(GEOMETRY, 4326),
    ADD COLUMN IF NOT EXISTS boundary_source VARCHAR(1000);

CREATE UNIQUE INDEX IF NOT EXISTS ix_authorities_ons_code ON authorities (ons_code);
