-- LexGuard seed data
-- password hash below = bcrypt of "Demo1234!" (12 rounds)

ALTER TABLE users ADD COLUMN IF NOT EXISTS password_hash VARCHAR(255);

INSERT INTO organizations (id, name, slug, is_active, created_at, updated_at)
VALUES (
  gen_random_uuid(),
  'LexGuard Demo Org',
  'lexguard-demo',
  true,
  NOW(),
  NOW()
) ON CONFLICT (slug) DO NOTHING;

DO $$
DECLARE
  v_org_id UUID;
  v_admin_id UUID := gen_random_uuid();
  v_viewer_id UUID := gen_random_uuid();
BEGIN
  SELECT id INTO v_org_id FROM organizations WHERE slug = 'lexguard-demo';

  INSERT INTO users (id, org_id, email, full_name, auth0_sub, password_hash, role, is_active, created_at, updated_at)
  VALUES (
    v_admin_id, v_org_id,
    'admin@lexguard.demo', 'Demo Admin',
    'local|admin-seed-001',
    '$2b$12$LQv3c1yqBWVHxkd0LHAkCOYz6TtxMQJqhN8/lewFhkHOlRl5YNAeq',
    'admin', true, NOW(), NOW()
  ) ON CONFLICT DO NOTHING;

  INSERT INTO users (id, org_id, email, full_name, auth0_sub, password_hash, role, is_active, created_at, updated_at)
  VALUES (
    v_viewer_id, v_org_id,
    'viewer@lexguard.demo', 'Demo Viewer',
    'local|viewer-seed-001',
    '$2b$12$LQv3c1yqBWVHxkd0LHAkCOYz6TtxMQJqhN8/lewFhkHOlRl5YNAeq',
    'viewer', true, NOW(), NOW()
  ) ON CONFLICT DO NOTHING;
END $$;

SELECT u.email, u.role, o.name AS org FROM users u JOIN organizations o ON u.org_id = o.id;
