ALTER TABLE studio_accounts DROP CONSTRAINT studio_accounts_role_check;
ALTER TABLE studio_accounts ADD CONSTRAINT studio_accounts_role_check CHECK (role IN ('USER1','USER2','DEVELOPER','ADMINISTRATOR'));
ALTER TABLE studio_role_permissions DROP CONSTRAINT studio_role_permissions_role_check;
ALTER TABLE studio_role_permissions ADD CONSTRAINT studio_role_permissions_role_check CHECK (role IN ('USER1','USER2','DEVELOPER','ADMINISTRATOR'));
