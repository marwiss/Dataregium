-- This file was generated with the assistance of an AI coding tool.
-- Boverket's catalogue of plan provisions, as this installation fetched it from Boverket's API with
-- `dataregium geo catalogue` (F255 a): each provision's id and wording, for DP-Krav-0017 (a provision's wording is the
-- catalogue's). The installation is the licensee; the server never asks Boverket while it checks a plan.
CREATE TABLE geo.plan_provisions (
    id text PRIMARY KEY,
    wording text NOT NULL,
    release text NOT NULL,
    fetched_at text NOT NULL
);
