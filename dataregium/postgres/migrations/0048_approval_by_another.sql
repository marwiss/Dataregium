-- This file was generated with the assistance of an AI coding tool.
-- Whether a change set is approved by another person than the one who proposed it (F337 b). The projects there are keep
-- their way of working; the server creates new ones with it on (F354 a).
ALTER TABLE projects ADD COLUMN IF NOT EXISTS approval_by_another boolean NOT NULL DEFAULT false;
