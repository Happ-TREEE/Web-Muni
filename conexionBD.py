import pymysql.cursors
import pymysql as dbc
from config import Config

class Conexion:
    def __init__(self):
        self.dblink = dbc.connect(
            host=Config.DB_HOST,
            user=Config.DB_USER,
            passwd=Config.DB_PASSWORD,
            db=Config.DB_NAME,
            port=Config.DB_PORT,
            cursorclass=pymysql.cursors.DictCursor
        )

    @property
    def open(self):
        return self.dblink
    
    def cerrar(self):
        if self.dblink and self.dblink.open:
            self.dblink.close()