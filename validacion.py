import cv2
import numpy as np
from keras_facenet import FaceNet
import pickle
import os

IMG_SIZE = 160
MODEL_DIR = "model"

CLASSIFIER_FILE = os.path.join(MODEL_DIR, "clasificador_svm.pkl")
LABELS_FILE = os.path.join(MODEL_DIR, "labels.pkl")

# ==============================
# Cargar clasificador y etiquetas
# ==============================
clf = pickle.load(open(CLASSIFIER_FILE, "rb"))
label_encoder = pickle.load(open(LABELS_FILE, "rb"))

# ==============================
# Cargar FaceNet
# ==============================
print("🔄 Cargando FaceNet...")
embedder = FaceNet()

# ==============================
# Función de predicción
# ==============================
def predecir(img):

    img = cv2.cvtColor(img, cv2.COLOR_BGR2RGB)
    img = cv2.resize(img, (IMG_SIZE, IMG_SIZE))
    img = img.astype("float32") / 255.0

    img = np.expand_dims(img, axis=0)

    # Generar embedding (512 dimensiones)
    embedding = embedder.embeddings(img)

    # SVM predice
    pred = clf.predict(embedding)[0]
    prob = clf.predict_proba(embedding)[0][pred]

    nombre = label_encoder.inverse_transform([pred])[0]

    print(f"👤 Predicción: {nombre}")
    print(f"📊 Confianza: {prob * 100:.2f}%")

    return nombre, prob

# ==============================
# Captura de video en tiempo real
# ==============================
def captura_en_tiempo_real():
    # Abrir la cámara (0 es para la cámara por defecto)
    cap = cv2.VideoCapture(0)

    # Variable para controlar el "doble escape"
    tecla_esc = False

    while True:
        # Leer un frame de la cámara
        ret, frame = cap.read()
        if not ret:
            print("❌ Error al capturar el frame")
            break

        # Mostrar el frame
        cv2.imshow("Cámara", frame)

        # Llamar a la función de predicción para el frame
        nombre, prob = predecir(frame)

        # Espera por la tecla 'q' dos veces para salir
        key = cv2.waitKey(1) & 0xFF

        if key == ord('q'):  # Primer 'q' presionada
            if tecla_esc:
                break  # Sale del bucle si ya presionó 'q' previamente
            tecla_esc = True
            print("🔴 Presionaste 'q' nuevamente para salir.")
        else:
            tecla_esc = False

    # Liberar la cámara y cerrar las ventanas
    cap.release()
    cv2.destroyAllWindows()

# ==============================
# EJEMPLO
# ==============================

if __name__ == "__main__":
    captura_en_tiempo_real()
