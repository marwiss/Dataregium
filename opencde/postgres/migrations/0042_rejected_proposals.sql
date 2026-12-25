-- This file was generated with the assistance of an AI coding tool.
-- A change set may be rejected by whoever approves (F304 b). It may run again over itself, as the last migration does
-- in the upgrade check's test.
ALTER TABLE proposals DROP CONSTRAINT IF EXISTS proposals_state_check;
ALTER TABLE proposals ADD CONSTRAINT proposals_state_check
    CHECK (state IN ('queued', 'running', 'clean', 'issues', 'failed', 'approved', 'rejected'));
