-- Give the Watchtower managed identity (wt-id) read access to the summary view only.
-- Run as the Entra admin after Watchtower is deployed. Safe to run more than once.
IF NOT EXISTS (SELECT 1 FROM sys.database_principals WHERE name = 'wt-id')
    CREATE USER [wt-id] FROM EXTERNAL PROVIDER;
GO
GRANT SELECT ON dbo.records_health TO [wt-id];
GO
