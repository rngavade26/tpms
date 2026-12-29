from flask_sqlalchemy import SQLAlchemy
from flask_wtf import CSRFProtect

db = SQLAlchemy()
csrf = CSRFProtect()


# Takes SQLite's write lock before a check that must still be true when the change is saved.
# A second request waits here until the first one commits, then checks the new data.
def lock_for_write():
    connection = db.session.connection()
    if not connection.connection.driver_connection.in_transaction:
        connection.exec_driver_sql("BEGIN IMMEDIATE")
        db.session.expire_all()
