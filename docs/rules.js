// Your known errors. Copy a line and change it to add more. First match wins.
// RULE("text in the error", "cause", "suggested fix", "safe to rerun?")
RULE("PRIMARY KEY", "Duplicate rows were loaded into a table with a primary key.", "Check for a repeated or partial load, then remove the duplicates.", "Not until duplicates are handled");
RULE("duplicate key", "Duplicate rows broke a unique index.", "Check for a repeated or partial load, then remove the duplicates.", "Not until duplicates are handled");
RULE("ORA-00001", "Duplicate rows broke a unique constraint.", "Check for a repeated or partial load, then remove the duplicates.", "Not until duplicates are handled");
RULE("Cannot open file", "The source file is missing or cannot be read.", "Check that the file arrived, then its path, name and permissions.", "Yes, once the file is available");
RULE("ORA-01653", "The Oracle tablespace is full.", "Ask the DBA to add space.", "Yes, after checking for a partial load");
RULE("filegroup is full", "The SQL Server database has run out of space.", "Ask the DBA to add space.", "Yes, after checking for a partial load");
RULE("ORA-12899", "A value is longer than the target column.", "Find the long value, then widen the column or trim it.", "Not until the length is fixed");
RULE("would be truncated", "A value is longer than the target column.", "Find the long value, then widen the column or trim it.", "Not until the length is fixed");
RULE("ORA-01017", "The Oracle username or password is wrong.", "Check the datastore login, and whether the password changed.", "Yes, once the login works");
RULE("Login failed", "The SQL Server login was rejected.", "Check the datastore login, and whether the password changed.", "Yes, once the login works");
RULE("ORA-12541", "The Oracle listener is not responding.", "Check that the database and listener are running.", "Yes, once the connection works");
RULE("timeout expired", "The database did not respond in time.", "Check the server, network and any blocking queries.", "Yes, once the database responds");
RULE("deadlock", "Two processes blocked each other.", "Check which jobs load the same table at the same time.", "Usually yes, after checking for a partial load");
