# NETWATER Database Architecture

NETWATER utilizes SQLAlchemy 2.0 ORM to provide database abstraction.

## Default Storage (SQLite)
By default, NETWATER uses a local SQLite database file:
- Location: `./netwater.db`
- Connection URL: `sqlite:///./netwater.db`
- Concurrency: Thread safety handled with `check_same_thread=False` and SQLite foreign key support enabled on connect.

## Migration Path to PostgreSQL
To switch to an enterprise PostgreSQL instance:
1. Ensure PostgreSQL is running and database exists:
   ```bash
   createdb netwater
   ```
2. Update the `NETWATER_DATABASE_URL` setting in `.env`:
   ```env
   NETWATER_DATABASE_URL=postgresql+psycopg2://user:password@localhost:5432/netwater
   ```
3. Run initialization:
   ```bash
   python database/init_db.py
   ```
All tables and relationships will be created automatically.
