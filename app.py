import os
from flask import Flask
from routes.usuario import ws_usuario
from routes.reconocimiento import ws_reconocimiento

app = Flask(__name__)

app.config['UPLOAD_FOLDER'] = './uploads' 
app.config['ALLOWED_EXTENSIONS'] = {'png', 'jpg', 'jpeg', 'gif', 'bmp'}  

if not os.path.exists(app.config['UPLOAD_FOLDER']):
    os.makedirs(app.config['UPLOAD_FOLDER'])

app.register_blueprint(ws_usuario)
app.register_blueprint(ws_reconocimiento)


@app.route("/")
def dashboard_inicio():
    return ("inicio.html")

if __name__ == "__main__":
    app.run(port=3006, debug=True, host="0.0.0.0")