-- This file was generated with the assistance of an AI coding tool.
-- How a project's mirror signs in to its forge (F206 c): with the token a manager gave, sealed, or with the server's
-- GitHub App, which an administrator chose and whose token the server asks for at each push and never keeps.
ALTER TABLE project_remotes ADD COLUMN auth text NOT NULL DEFAULT 'token' CHECK (auth IN ('token', 'github-app'));
