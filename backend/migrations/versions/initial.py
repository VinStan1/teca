from alembic import op

revision="0001"
down_revision=None

def upgrade():
    for statement in SQL.split(";"):
        if statement.strip():
            op.execute(statement)

SQL="""
CREATE TABLE settings(key TEXT PRIMARY KEY,value TEXT NOT NULL);
CREATE TABLE cards(
 id INTEGER PRIMARY KEY,kind TEXT NOT NULL CHECK(kind IN ('book','art','coin','unknown')),
 title TEXT NOT NULL,series TEXT NOT NULL,number TEXT NOT NULL,numkey TEXT NOT NULL,sortkey TEXT NOT NULL,
 info TEXT NOT NULL,reference INTEGER NOT NULL DEFAULT 0,created TEXT NOT NULL,updated TEXT NOT NULL,
 rev INTEGER NOT NULL DEFAULT 1,search TEXT NOT NULL);
CREATE INDEX seq ON cards(series,sortkey);
CREATE INDEX numeric_search ON cards(numkey);
CREATE INDEX category ON cards(kind);
CREATE TABLE copies(
 id INTEGER PRIMARY KEY,card INTEGER NOT NULL REFERENCES cards(id), code TEXT NOT NULL UNIQUE,
 state TEXT NOT NULL CHECK(state IN ('pending','confirmed','trash','merged')),
 previous TEXT, owned INTEGER NOT NULL, favorite INTEGER NOT NULL, info TEXT NOT NULL,
 created TEXT NOT NULL,updated TEXT NOT NULL,rev INTEGER NOT NULL DEFAULT 1,search TEXT NOT NULL);
CREATE INDEX items ON copies(card,state);
CREATE INDEX queue ON copies(state);
CREATE TABLE estimates(
 id INTEGER PRIMARY KEY,copy INTEGER NOT NULL REFERENCES copies(id),low INTEGER CHECK(low>=0),
 high INTEGER CHECK(high>=0),currency TEXT NOT NULL,stamp TEXT,note TEXT,current INTEGER NOT NULL,
 created TEXT NOT NULL,CHECK(low IS NULL OR high IS NULL OR low<=high));
CREATE UNIQUE INDEX one_estimate ON estimates(copy) WHERE current=1;
CREATE INDEX history ON estimates(copy);
CREATE TABLE relations(src INTEGER NOT NULL REFERENCES cards(id),dst INTEGER NOT NULL REFERENCES cards(id),
 reason TEXT NOT NULL,PRIMARY KEY(src,dst),CHECK(src!=dst));
CREATE TABLE blobs(hash TEXT PRIMARY KEY,bytes INTEGER NOT NULL,format TEXT,width INTEGER,height INTEGER,pages INTEGER,status TEXT NOT NULL);
CREATE TABLE occurrences(id INTEGER PRIMARY KEY,source TEXT NOT NULL,path TEXT NOT NULL,pathkey TEXT NOT NULL,
 name TEXT NOT NULL,hash TEXT NOT NULL REFERENCES blobs(hash),batch TEXT NOT NULL,created TEXT NOT NULL,
 proposal TEXT NOT NULL,UNIQUE(source,pathkey,hash));
CREATE INDEX same ON occurrences(hash);
CREATE INDEX lot ON occurrences(batch);
CREATE TABLE photos(id INTEGER PRIMARY KEY,copy INTEGER NOT NULL REFERENCES copies(id),
 occurrence INTEGER NOT NULL UNIQUE REFERENCES occurrences(id),role TEXT NOT NULL,position INTEGER NOT NULL,
 caption TEXT NOT NULL DEFAULT '',cover INTEGER NOT NULL,detached INTEGER NOT NULL DEFAULT 0);
CREATE INDEX gallery ON photos(copy,detached,position);
CREATE TABLE events(id INTEGER PRIMARY KEY,action TEXT NOT NULL,leader INTEGER NOT NULL REFERENCES copies(id),
 payload TEXT NOT NULL,created TEXT NOT NULL,undone INTEGER NOT NULL DEFAULT 0,token TEXT UNIQUE);
CREATE INDEX groups ON events(leader,undone);
CREATE TABLE batches(id TEXT PRIMARY KEY,created TEXT NOT NULL,summary TEXT NOT NULL);
"""
