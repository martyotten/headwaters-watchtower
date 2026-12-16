-- Headwaters records schema. Safe to run more than once.

IF OBJECT_ID('dbo.records') IS NULL
CREATE TABLE dbo.records (
    record_id     INT IDENTITY(1, 1) PRIMARY KEY,
    title         NVARCHAR(400)  NOT NULL,
    category      NVARCHAR(100)  NULL,      -- e.g. contract, invoice, engagement letter
    owner         NVARCHAR(200)  NULL,      -- who is responsible for the record
    storage_uri   NVARCHAR(1000) NULL,      -- where the file itself lives, if anywhere
    size_bytes    BIGINT         NOT NULL CONSTRAINT df_records_size DEFAULT 0,
    created_at    DATETIME2      NOT NULL CONSTRAINT df_records_created DEFAULT SYSUTCDATETIME(),
    retain_until  DATE           NULL,      -- dispose of the record after this date
    legal_hold    BIT            NOT NULL CONSTRAINT df_records_hold DEFAULT 0,
    disposed_at   DATETIME2      NULL       -- set when the record is destroyed
);
GO

-- Counts only. Watchtower can read this view and nothing else: no titles, owners or links leave the database.
CREATE OR ALTER VIEW dbo.records_health AS
SELECT
    COUNT(*)                                                                            AS records_total,
    COALESCE(SUM(size_bytes), 0)                                                        AS records_bytes,
    SUM(CASE WHEN owner IS NULL OR LTRIM(owner) = '' THEN 1 ELSE 0 END)                 AS records_without_owner,
    SUM(CASE WHEN retain_until IS NULL THEN 1 ELSE 0 END)                               AS records_without_retention,
    SUM(CASE WHEN retain_until < CAST(SYSUTCDATETIME() AS DATE) AND legal_hold = 0
             THEN 1 ELSE 0 END)                                                         AS retention_overdue,
    SUM(CASE WHEN retain_until >= CAST(SYSUTCDATETIME() AS DATE)
              AND retain_until <= DATEADD(DAY, 30, CAST(SYSUTCDATETIME() AS DATE))
             THEN 1 ELSE 0 END)                                                         AS retention_due_30d,
    SUM(CAST(legal_hold AS INT))                                                        AS records_on_legal_hold,
    SUM(CASE WHEN created_at > DATEADD(HOUR, -24, SYSUTCDATETIME()) THEN 1 ELSE 0 END)  AS records_added_24h
FROM dbo.records
WHERE disposed_at IS NULL;
GO
