CREATE TABLE records (
  collection TEXT NOT NULL,
  id TEXT NOT NULL,
  data TEXT NOT NULL,
  revision TEXT NOT NULL,
  PRIMARY KEY (collection, id)
);
