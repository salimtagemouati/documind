-- DocuMind migration: drop the unused billing columns. Idempotent, but NOT reversible.
-- Optional: the application ignores these columns if they remain. Export any
-- subscription data you still need before running this.
DROP INDEX IF EXISTS idx_users_stripe_customer_id;
ALTER TABLE users DROP COLUMN IF EXISTS stripe_customer_id;
ALTER TABLE users DROP COLUMN IF EXISTS stripe_subscription_id;
ALTER TABLE users DROP COLUMN IF EXISTS subscription_status;
ALTER TABLE users DROP COLUMN IF EXISTS subscription_tier;
